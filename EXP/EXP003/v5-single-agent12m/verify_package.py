"""Verify the single-agent variant against the last submitted 12-minute bundle."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import json
import runpy
import tempfile
import zipfile
import difflib
import yaml

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT.parent / 'v2-budgetfit12m/outputs/kernel-v1/submission.zip'
EXPECTED = {'agent.yaml', 'eval_config.yaml', 'configs/sampling.yaml', 'prompts/system.md'}
REMOVED = {'code_analyzer.yaml', 'configs/analyzer_sampling.yaml', 'prompts/code_analyzer.md'}


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor('!include', lambda loader, node: {'include': loader.construct_scalar(node)})


def safe_path(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or ':' in name or p.is_absolute() or '..' in p.parts or p.as_posix() != name:
        raise ValueError(f'Unsafe path: {name!r}')


def validate(files, baseline, manifest):
    for name in files:
        safe_path(name)
    if set(files) != EXPECTED or set(baseline) - set(files) != REMOVED:
        raise ValueError('Wrong package files or analyzer leftovers')
    parsed = {n: yaml.load(c, Loader=Loader) for n, c in files.items() if n.endswith('.yaml')}

    def check_refs(value):
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ('include', 'config_path'):
                    safe_path(v)
                    if v not in files:
                        raise ValueError('Missing include')
                else:
                    check_refs(v)
        elif isinstance(value, list):
            for v in value:
                check_refs(v)

    for config in parsed.values():
        check_refs(config)
    for name in ('eval_config.yaml', 'configs/sampling.yaml'):
        if files[name] != baseline[name]:
            raise ValueError(f'Budget/sampling drift: {name}')
    if parsed['eval_config.yaml'] != {'evaluation': {'timeout_seconds': 240, 'max_tool_calls': 28, 'max_time_minutes': 12, 'max_turns': 80}}:
        raise ValueError('Unexpected budgets')
    expected_agent = yaml.load(baseline['agent.yaml'], Loader=Loader)
    expected_agent['tools'] = [t for t in expected_agent['tools'] if not isinstance(t, dict)]
    if parsed['agent.yaml'] != expected_agent:
        raise ValueError('Changed model/tools or retained sub-agent')
    if len(expected_agent['tools']) != 9 or expected_agent['model'] != 'gemma-4-31b-it-qat-w4a16-ct':
        raise ValueError('Unexpected baseline')
    prompt = files['prompts/system.md'].decode()
    if any(token in prompt.lower() for token in ('analyzer', 'sub-agent', 'agent_tool', 'make a binary task triage decision')):
        raise ValueError('Residual delegation or second triage instructions')
    if 'proceed directly to solving it yourself' not in prompt or 'screen for obvious HARD cases before exploring' not in prompt:
        raise ValueError('Wrong solve order')
    old_prompt = baseline['prompts/system.md'].decode()
    for line in old_prompt.splitlines():
        if line.startswith('   - ') and line not in prompt:
            raise ValueError('Conservative scope criterion removed')
    for line in ('Run the most relevant tests with run_command.', 'Do not modify tests or test-runner configuration', 'After the patch is verified, call submit_patch as the final tool action.'):
        if line not in prompt:
            raise ValueError('Safety/verification instruction removed')
    if {n: hashlib.sha256(v).hexdigest() for n, v in files.items()} != manifest['expected_file_sha256']:
        raise ValueError('Unexpected source drift')


def main():
    manifest = json.loads((ROOT / 'outputs/variant-manifest.json').read_text())
    assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == manifest['baseline_zip_sha256']
    with zipfile.ZipFile(BASELINE) as z:
        assert z.testzip() is None
        baseline = {n: z.read(n) for n in z.namelist()}
    paths = list((ROOT / 'submission').rglob('*'))
    assert all(not p.is_symlink() for p in paths)
    files = {p.relative_to(ROOT / 'submission').as_posix(): p.read_bytes() for p in paths if p.is_file()}
    validate(files, baseline, manifest)
    source = ROOT / 'kernel/single_agent_submission.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    embedded = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'FILES' for t in n.targets))
    assert {n: c.encode() for n, c in embedded.items()} == files
    packer = runpy.run_path(str(source))
    with tempfile.TemporaryDirectory(prefix='exp003-single-agent-') as tmp:
        path = packer['main'](Path(tmp))
        data = path.read_bytes()
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None and len(z.namelist()) == 4
            assert {n: z.read(n) for n in z.namelist()} == files
            assert all(i.create_system == 3 for i in z.infolist())
        assert packer['main'](Path(tmp)).read_bytes() == data
        (ROOT / 'outputs/submission-local.zip').write_bytes(data)
    cases = {
        'missing_file': lambda f: f.pop('prompts/system.md'),
        'missing_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'prompts/missing.md')}),
        'parent_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'../system.md')}),
        'absolute_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'/tmp/system.md')}),
        'traversal_entry': lambda f: f.update({'../escape': b'bad'}),
        'child_leftover': lambda f: f.update({'code_analyzer.yaml': baseline['code_analyzer.yaml']}),
        'delegation_leftover': lambda f: f.update({'agent.yaml': baseline['agent.yaml']}),
        'wrong_time': lambda f: f.update({'eval_config.yaml': f['eval_config.yaml'].replace(b'max_time_minutes: 12', b'max_time_minutes: 10')}),
        'wrong_output': lambda f: f.update({'configs/sampling.yaml': f['configs/sampling.yaml'].replace(b'8192', b'16384')}),
        'prompt_drift': lambda f: f.update({'prompts/system.md': f['prompts/system.md'] + b'Extra\n'}),
    }
    negative = {}
    for name, mutate in cases.items():
        candidate = files.copy()
        mutate(candidate)
        try:
            validate(candidate, baseline, manifest)
        except (ValueError, yaml.YAMLError):
            negative[name] = 'PASS (rejected)'
        else:
            raise AssertionError(f'Accepted invalid package: {name}')
    changed = sorted(n for n in files if files[n] != baseline[n])
    assert changed == ['agent.yaml', 'prompts/system.md']
    diff = ''.join(''.join(difflib.unified_diff(baseline[n].decode().splitlines(True), files[n].decode().splitlines(True), fromfile='latest/' + n, tofile='single-agent/' + n)) for n in changed)
    (ROOT / 'outputs/changes.diff').write_text(diff, encoding='utf-8')
    result = {'status': 'PASS', 'baseline_submission': 57887168, 'changed_files': changed, 'removed_files': sorted(REMOVED), 'unchanged_files': ['configs/sampling.yaml', 'eval_config.yaml'], 'negative_cases': negative, 'zip_bytes': len(data), 'zip_sha256': hashlib.sha256(data).hexdigest(), 'model_evaluation_run': False}
    (ROOT / 'outputs/preflight.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
