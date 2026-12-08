"""Verify the actual V7 bundle, cached official schema, launcher and failure paths."""
import importlib
import io
import json
import os
import re
import subprocess
import sys
import types
import zipfile
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
from build_candidate import BASE, BASE_SHA, PROMPT, ROOT, SOURCE, make_prompt, package
import hashlib

PROJECT = ROOT.parents[2]
OFFICIAL = PROJECT / 'EXP/EXP004/outputs/official/source/adk_submission'


def read_archive(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or archive.testzip() is not None:
            raise ValueError('Duplicate entry or bad CRC')
        for name in names:
            p = PurePosixPath(name)
            if '\\' in name or ':' in name or p.is_absolute() or '..' in p.parts:
                raise ValueError('Unsafe archive path')
        return {name: archive.read(name) for name in names}


def validate(files, baseline):
    if set(files) != set(baseline):
        raise ValueError('Missing or extra package file')
    for name in files:
        if name != PROMPT and files[name] != baseline[name]:
            raise ValueError('Protected file changed: ' + name)
    expected = make_prompt(baseline[PROMPT].decode(), SOURCE.read_bytes()).encode()
    if files[PROMPT] != expected:
        raise ValueError('Prompt or embedded-script drift')
    prompt = files[PROMPT].decode()
    if '{' in prompt or '}' in prompt:
        raise ValueError('Potential ADK state-template collision')
    if prompt.count('get_code_neighbors(node=that_symbol, max_neighbors=8)') != 1:
        raise ValueError('Missing bounded graph stage')
    first_step = next(line for line in prompt.splitlines() if line.startswith('1. '))
    if any(name not in first_step for name in ('run_command', 'get_code_neighbors', 'search_similar_code',
                                               'get_code_subgraph', 'EASY/HARD', 'submit_patch')):
        raise ValueError('Missing single-step screening action')


def official_schema_check():
    # Load the real cached validation modules without importing optional ADK runtime dependencies.
    name = '_official_v7_validation'
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(OFFICIAL)]
    sys.modules[name] = pkg
    discovery = importlib.import_module(name + '.discovery')
    loader = importlib.import_module(name + '.yaml_loader')
    schema = importlib.import_module(name + '.schema')
    discovery.validate_directory(ROOT / 'submission')
    results = {}
    for filename in ('agent.yaml', 'code_analyzer.yaml'):
        loaded = loader.load_yaml(ROOT / 'submission' / filename, ROOT / 'submission')
        config = schema.SandboxedAgentConfig.model_validate(loaded).root
        if config.skills:
            raise AssertionError('Unexpected skill')
        results[filename] = 'PASS'
    for filename in ('eval_config.yaml', 'configs/sampling.yaml', 'configs/analyzer_sampling.yaml'):
        loader.load_yaml(ROOT / 'submission' / filename, ROOT / 'submission')
        results[filename] = 'PASS'
    return results


def tests(command, filename):
    run = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    log = run.stdout + run.stderr
    (ROOT / 'outputs' / filename).write_text(log, encoding='utf-8')
    if run.returncode or not re.search(r'\nOK(?: \(skipped=\d+\))?\s*$', log):
        raise AssertionError(filename + ' failed:\n' + log)
    return {'returncode': run.returncode, 'summary': log.strip().splitlines()[-1],
            'tests': int(re.search(r'Ran (\d+) tests', log).group(1)), 'log': filename}


def real_repo_smoke():
    repo = PROJECT / 'EXP/EXP005/gemini_workspace/current_task/repo'
    if not (repo / 'fastapi/applications.py').is_file():
        return {'status': 'NOT_RUN', 'reason': 'Complete cached FastAPI source is absent'}
    def hashes():
        return {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (repo / 'fastapi').rglob('*.py')}
    before = hashes()
    run = subprocess.run([sys.executable, '-I', '-S', str(SOURCE)],
                         input=json.dumps([[], [], ['separate_input_output_schemas']]),
                         capture_output=True, encoding='utf-8', timeout=15, cwd=repo)
    if run.returncode or run.stderr:
        raise AssertionError('Actual repository smoke failed: ' + run.stderr[:300])
    found = json.loads(run.stdout)
    if not any(item['path'].startswith('fastapi/') for item in found['candidates']):
        raise AssertionError('Actual FastAPI implementation was not localized: ' + run.stdout)
    assert before == hashes()
    result = {'status': 'PASS', 'repository': str(repo), 'source_hashes_unchanged': True,
              'scope': 'localization only; no EASY/HARD, root-cause or repair evaluation', 'result': found}
    (ROOT / 'outputs/real-repo-smoke.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return {'status': 'PASS', 'evidence': 'real-repo-smoke.json',
            'candidate_paths': [item['path'] for item in found['candidates']], 'partial': found['partial']}


def main():
    base_data = (BASE / 'submission.zip').read_bytes()
    assert hashlib.sha256(base_data).hexdigest() == BASE_SHA
    baseline = read_archive(base_data)
    paths = list((ROOT / 'submission').rglob('*'))
    assert not any(p.is_symlink() for p in paths)
    files = {p.relative_to(ROOT / 'submission').as_posix(): p.read_bytes() for p in paths if p.is_file()}
    validate(files, baseline)
    data = (ROOT / 'submission.zip').read_bytes()
    assert read_archive(data) == files
    assert package(files) == data == package(files)
    manifest = json.loads((ROOT / 'outputs/manifest.json').read_text())
    assert manifest['zip_sha256'] == hashlib.sha256(data).hexdigest()
    assert manifest['locator_sha256'] == hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    official = official_schema_check()
    mutations = {
        'missing_prompt': lambda f: f.pop(PROMPT),
        'extra_skill': lambda f: f.update({'skills/triage/SKILL.md': b'unexpected'}),
        'budget_drift': lambda f: f.update({'eval_config.yaml': b'evaluation: {}\n'}),
        'model_drift': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'31b', b'e4b')}),
        'analyzer_removed': lambda f: f.pop('code_analyzer.yaml'),
        'analyzer_prompt_drift': lambda f: f.update({'prompts/code_analyzer.md': b'changed'}),
        'unsafe_include': lambda f: f.update({'agent.yaml': f['agent.yaml'].replace(b'prompts/system.md', b'../system.md')}),
        'bootstrap_drift': lambda f: f.update({PROMPT: f[PROMPT].replace(b'base64.b64decode', b'base64.b85decode')}),
        'template_brace_collision': lambda f: f.update({PROMPT: f[PROMPT].replace(b'[[],[],[]]', b'{"paths":[]}')}),
        'graph_budget_drift': lambda f: f.update({PROMPT: f[PROMPT].replace(b'max_neighbors=8', b'max_neighbors=80')}),
        'source_location_assumption': lambda f: f.update({PROMPT: f[PROMPT] + b'Run python3 /workspace/locator.py\n'}),
    }
    negative = {}
    for label, change in mutations.items():
        altered = files.copy()
        change(altered)
        try:
            validate(altered, baseline)
        except ValueError as exc:
            negative[label] = 'REJECTED: ' + str(exc)
        else:
            raise AssertionError('Accepted ' + label)
    for label, bad in (('damaged_zip', data[:-12]), ('non_zip', b'not a zip'),
                       ('unsafe_zip_path', package({'../escape.md': b'x'}))):
        try:
            read_archive(bad)
        except (ValueError, zipfile.BadZipFile):
            negative[label] = 'REJECTED'
        else:
            raise AssertionError('Accepted ' + label)
    duplicate = io.BytesIO()
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with zipfile.ZipFile(duplicate, 'w') as archive:
            archive.writestr('agent.yaml', b'x')
            archive.writestr('agent.yaml', b'y')
    try:
        read_archive(duplicate.getvalue())
    except ValueError:
        negative['duplicate_zip_entry'] = 'REJECTED'
    else:
        raise AssertionError('Accepted duplicate entry')
    windows = tests([sys.executable, '-B', str(ROOT / 'test_locator.py')], 'windows-tests.log')
    linux = None
    if os.name == 'nt':
        linux_path = '/mnt/' + ROOT.drive[0].lower() + ROOT.as_posix()[2:] + '/test_locator.py'
        linux = tests(['wsl.exe', '--distribution', 'Ubuntu-2204', '--exec', 'python3', '-B', linux_path],
                      'linux-tests.log')
    assert hashlib.sha256((BASE / 'submission.zip').read_bytes()).hexdigest() == BASE_SHA
    result = {
        'status': 'PASS', 'candidate': manifest['candidate'], 'official_cached_source': str(OFFICIAL),
        'official_directory_yaml_schema': official, 'changed_package_files': [PROMPT],
        'unchanged_package_files': sorted(set(files) - {PROMPT}), 'file_count': len(files),
        'source_matches_embedded_payload': True, 'no_literal_ADK_template_braces': True,
        'deterministic_zip': True, 'zip_crc': 'PASS', 'zip_sha256': hashlib.sha256(data).hexdigest(),
        'negative_package_cases': negative, 'negative_cases_count': len(negative),
        'windows_tests': windows, 'linux_tests': linux,
        'real_repository_smoke': real_repo_smoke(),
        'full_ADK_compilation': False, 'model_evaluation_run': False, 'official_verifier_run': False,
        'kaggle_push': False, 'scoring_submission': False,
    }
    (ROOT / 'outputs/preflight.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
