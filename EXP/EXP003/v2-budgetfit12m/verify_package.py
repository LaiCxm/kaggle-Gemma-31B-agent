"""Audit this budget-only variant against the immutable scored V2 bundle."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import json
import runpy
import tempfile
import zipfile

import yaml


ROOT = Path(__file__).resolve().parent
BASELINE = ROOT.parent / 'outputs/submission-57634655/submission.zip'
BASELINE_SHA = '5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c'
EXPECTED_FILES = {
    'agent.yaml', 'code_analyzer.yaml', 'eval_config.yaml',
    'configs/sampling.yaml', 'configs/analyzer_sampling.yaml',
    'prompts/system.md', 'prompts/code_analyzer.md',
}


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor('!include', lambda loader, node: {'include': loader.construct_scalar(node)})


def safe_path(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or ':' in name or p.is_absolute() or '..' in p.parts or p.as_posix() != name:
        raise ValueError(f'Unsafe package path: {name!r}')
    return name


def validate(files, baseline):
    for name in files:
        safe_path(name)
    if set(files) != EXPECTED_FILES:
        raise ValueError('Missing or unexpected package file')
    parsed = {n: yaml.load(c, Loader=Loader) for n, c in files.items() if n.endswith('.yaml')}

    def refs(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ('include', 'config_path'):
                    safe_path(child)
                    if child not in files:
                        raise ValueError(f'Missing reference: {child}')
                else:
                    refs(child)
        elif isinstance(value, list):
            for child in value:
                refs(child)

    for config in parsed.values():
        refs(config)
    expected_eval = {'evaluation': {'timeout_seconds': 240, 'max_tool_calls': 28,
                                    'max_time_minutes': 12, 'max_turns': 80}}
    if parsed['eval_config.yaml'] != expected_eval:
        raise ValueError('Incorrect evaluation budgets')
    expected_sampling = yaml.safe_load(baseline['configs/sampling.yaml'])
    expected_sampling['max_output_tokens'] = 8192
    if parsed['configs/sampling.yaml'] != expected_sampling:
        raise ValueError('Unexpected sampling change')
    changed = sorted(n for n in files if files[n] != baseline[n])
    if changed != ['configs/sampling.yaml', 'eval_config.yaml']:
        raise ValueError(f'Unexpected changed files: {changed}')
    return changed


def main():
    assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == BASELINE_SHA
    with zipfile.ZipFile(BASELINE) as z:
        assert z.testzip() is None
        baseline = {n: z.read(n) for n in z.namelist()}
    paths = [p for p in (ROOT / 'submission').rglob('*') if p.is_file()]
    assert all(not p.is_symlink() for p in (ROOT / 'submission').rglob('*'))
    files = {p.relative_to(ROOT / 'submission').as_posix(): p.read_bytes() for p in paths}
    changed = validate(files, baseline)
    source = ROOT / 'kernel/budgetfit_submission.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    embedded = next(ast.literal_eval(n.value) for n in tree.body
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'FILES' for t in n.targets))
    assert {n: c.encode('utf-8') for n, c in embedded.items()} == files
    packer = runpy.run_path(str(source))
    with tempfile.TemporaryDirectory(prefix='exp003-budgetfit-') as tmp:
        first = packer['main'](Path(tmp))
        data = first.read_bytes()
        with zipfile.ZipFile(first) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(EXPECTED_FILES)
            assert {n: z.read(n) for n in z.namelist()} == files
        assert packer['main'](Path(tmp)).read_bytes() == data
        (ROOT / 'outputs/submission-local.zip').write_bytes(data)
    negative = {}
    cases = {
        'missing_file': lambda f: f.pop('prompts/code_analyzer.md'),
        'missing_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'prompts/missing.md')}),
        'parent_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'../system.md')}),
        'absolute_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'/tmp/system.md')}),
        'traversal_entry': lambda f: f.update({'../escape': b'bad'}),
        'wrong_budget': lambda f: f.update({'eval_config.yaml': f['eval_config.yaml'].replace(b'max_tool_calls: 28', b'max_tool_calls: 40')}),
        'prompt_drift': lambda f: f.update({'prompts/system.md': f['prompts/system.md'] + b'Changed\n'}),
    }
    for name, mutate in cases.items():
        candidate = files.copy()
        mutate(candidate)
        try:
            validate(candidate, baseline)
        except (ValueError, yaml.YAMLError):
            negative[name] = 'PASS (rejected)'
        else:
            raise AssertionError(f'Accepted invalid package: {name}')
    result = {'status': 'PASS', 'baseline_sha256': BASELINE_SHA, 'changed_files': changed,
              'unchanged_files': sorted(EXPECTED_FILES - set(changed)),
              'negative_cases': negative, 'deterministic_packaging': True,
              'zip_bytes': len(data), 'zip_sha256': hashlib.sha256(data).hexdigest(),
              'file_sha256': {n: hashlib.sha256(c).hexdigest() for n, c in sorted(files.items())},
              'model_evaluation_run': False}
    (ROOT / 'outputs/preflight.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
