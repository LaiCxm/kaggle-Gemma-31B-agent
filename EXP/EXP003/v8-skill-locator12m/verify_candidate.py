"""Check real official compilation and skill execution in a disposable WSL fixture.

Uses google-adk 1.34.0, adk-submission 0.2.13 and the cached official
adk-eval-core sandbox executor, with WSL as the local sandbox transport.
Does not load an LLM, access Kaggle, or exercise hidden-task grading.
"""
import ast
import asyncio
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[2]
BASE = ROOT.parent / 'v7-fixed-triage12m'
OLD = ROOT.parent / 'v7-fixed-triage10m'
SUB = ROOT / 'submission'
CHECKS = []


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    CHECKS.append(name)
    print('PASS:', name, flush=True)


def wsl_python(code, payload=None):
    result = subprocess.run(['wsl.exe', '--distribution', 'Ubuntu-2204', '--exec',
                             'python3', '-c', code], input=json.dumps(payload),
                            capture_output=True, encoding='utf-8', timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def static_checks():
    manifest = json.loads((ROOT / 'outputs/manifest.json').read_text())
    with zipfile.ZipFile(ROOT / 'submission.zip') as z:
        check('ZIP CRC and unique safe nine-file list', z.testzip() is None and
              len(z.namelist()) == len(set(z.namelist())) == 9 and
              all(not n.startswith('/') and '..' not in Path(n).parts for n in z.namelist()))
        files = {n: z.read(n) for n in z.namelist()}
    check('ZIP equals submission source and manifest hashes', all(
        (SUB / n).read_bytes() == v and hashlib.sha256(v).hexdigest() == manifest['files'][n]
        for n, v in files.items()))
    builder = load_module('old_builder', OLD / 'build_candidate.py')
    check('deterministic archive', builder.package(files) == (ROOT / 'submission.zip').read_bytes())
    with zipfile.ZipFile(BASE / 'submission.zip') as z:
        baseline = {n: z.read(n) for n in z.namelist()}
    check('only authorized existing files changed', [n for n in baseline if files[n] != baseline[n]] ==
          ['agent.yaml', 'prompts/system.md'])
    expected = baseline['prompts/system.md'].decode().split('\nLocator command:', 1)[0].rstrip() + '\n'
    expected = expected.replace('Run the locator via run_command',
                                'Load the code-locator skill and run its locator script')
    check('main prompt is user prose plus single approved entry correction',
          files['prompts/system.md'].decode() == expected and 'base64' not in expected)
    check('only skill registration changed in root YAML', files['agent.yaml'].decode().replace(
        '\nskills:\n  - skills/code-locator\n', '') == baseline['agent.yaml'].decode())
    a = ast.parse((OLD / 'locator.py').read_bytes())
    current_source = files['skills/code-locator/scripts/locate_code.py'].decode()
    scratch_exclusion = ("            if re.fullmatch(r'\\.adk_exec_[0-9a-f]{8}\\.py', name):\n"
                         '                continue\n')
    check('exact official scratch-file exclusion present', current_source.count(scratch_exclusion) == 1)
    b = ast.parse(current_source.replace(scratch_exclusion, ''))
    for name in ('validate', 'symbols_at', 'locate'):
        check('locator function preserved except approved scratch exclusion: ' + name, ast.dump(next(n for n in a.body if getattr(n, 'name', '') == name)) ==
              ast.dump(next(n for n in b.body if getattr(n, 'name', '') == name)))
    check('unchanged locator scan exclusions', ast.dump(next(n for n in a.body if isinstance(n, ast.Assign))) ==
          ast.dump(next(n for n in b.body if isinstance(n, ast.Assign))))
    example = next(line for line in files['skills/code-locator/SKILL.md'].decode().splitlines()
                   if line.startswith('Example args: '))
    example_args = json.loads(example.removeprefix('Example args: ').removesuffix('.'))
    check('skill invocation example has valid nested JSON', json.loads(example_args['anchors']) ==
          [['pkg/client.py'], ['Client.send'], ['DecodeError']])


def core_regressions():
    # Reuse the old suite's 21 function tests against the new script module.
    # Exclude the eight CLI tests for the superseded stdin/encoded launcher.
    code = '''import importlib.util,sys,unittest
from pathlib import Path
sys.dont_write_bytecode=True
old=Path('/mnt/d/kaggle/Gemma/EXP/EXP003/v7-fixed-triage10m')
new=Path('/mnt/d/kaggle/Gemma/EXP/EXP003/v8-skill-locator12m/submission/skills/code-locator/scripts/locate_code.py')
sys.path.insert(0,str(old))
spec=importlib.util.spec_from_file_location('locator',new)
m=importlib.util.module_from_spec(spec)
sys.modules['locator']=m
spec.loader.exec_module(m)
import test_locator
legacy={'test_read_only_and_repository_code_not_imported','test_bad_stdin_returns_structured_unavailable','test_array_form_avoids_instruction_template_braces','test_shell_metacharacters_are_data','test_unicode_input_paths_and_output_bound','test_embedded_launcher_runs_exact_source','test_runtime_digest_rejects_corrupted_source','test_exact_bash_command_and_heredoc_injection'}
names=[n for n in unittest.defaultTestLoader.getTestCaseNames(test_locator.LocatorTests) if n not in legacy]
assert len(names)==21
r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(test_locator.LocatorTests(n) for n in names))
raise SystemExit(not r.wasSuccessful())
'''
    r = subprocess.run(['wsl.exe', '--distribution', 'Ubuntu-2204', '--exec', 'python3', '-c', code],
                       capture_output=True, encoding='utf-8', timeout=30)
    (ROOT / 'outputs/migrated-core-tests-linux.log').write_text(r.stdout + r.stderr, encoding='utf-8')
    check('21 migrated core regressions pass on Linux', r.returncode == 0)


async def runtime_checks():
    from adk_submission import compile_submission, discover_skills, ModelRegistry
    from google.adk.skills import load_skill_from_dir
    from google.adk.tools.skill_toolset import SkillToolset
    from google.adk.tools.agent_tool import AgentTool

    wheel = PROJECT / 'EXP/EXP008/outputs/official-wheels/adk_eval_core-0.1.0-py3-none-any.whl'
    executor_path = ROOT / 'outputs/official_sandbox_base.py'
    with zipfile.ZipFile(wheel) as z:
        executor_path.write_bytes(z.read('adk_eval_core/sandbox/base.py'))
    official = load_module('official_sandbox_base', executor_path)

    class WslSandbox:
        work_dir = '/workspace'

        def write_file(self, path, content):
            wsl_python("import json,sys; from pathlib import Path; p,c=json.load(sys.stdin); Path('/workspace',p).write_text(c,encoding='utf-8')", [path, content])

        def run_command(self, command, timeout=300):
            try:
                r = subprocess.run(['wsl.exe', '--distribution', 'Ubuntu-2204', '--cd', self.work_dir,
                                    '--exec', 'bash', '-c', command], capture_output=True,
                                   encoding='utf-8', timeout=timeout + 5)
                return official.ExecutionResult(status='ok' if r.returncode == 0 else 'error',
                                                stdout=r.stdout, stderr=r.stderr, exit_code=r.returncode)
            except subprocess.TimeoutExpired:
                return official.ExecutionResult(status='timeout', exit_code=None)

    executor = official.AdkSandboxCodeExecutor(sandbox=WslSandbox(), timeout_seconds=20)
    aliases = ModelRegistry()
    model = 'gemma-4-31b-it-qat-w4a16-ct'
    aliases.register(model, model)
    names = ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch',
             'get_code_neighbors', 'search_similar_code', 'get_code_subgraph']
    tools = {}
    for name in names:
        def placeholder():
            raise AssertionError('Business tools are not executed by this compatibility test')
        placeholder.__name__ = name
        tools[name] = placeholder
    def compile_at(path):
        return compile_submission(path, tool_registry=tools, model_registry=aliases,
                                  code_executor=executor, script_timeout=600)
    compiled = compile_at(SUB)
    check('real official compiler accepts root, AgentTool and SkillToolset',
          compiled.name == 'native_31b_with_triage' and compiled.model == model and
          any(isinstance(t, AgentTool) for t in compiled.tools) and
          any(isinstance(t, SkillToolset) for t in compiled.tools))
    skill = load_skill_from_dir(SUB / 'skills/code-locator')
    check('official loader reads named Python script', skill.name == 'code-locator' and
          skill.resources.get_script('locate_code.py') is not None)
    check('official discovery sees skill', 'code-locator' in str(discover_skills(SUB)))
    for kind in ['missing-marker', 'mismatched-name']:
        with tempfile.TemporaryDirectory(prefix='gemma-skill-negative-') as td:
            copied = Path(td) / 'submission'
            shutil.copytree(SUB, copied)
            marker = copied / 'skills/code-locator/SKILL.md'
            if kind == 'missing-marker':
                marker.unlink()
            else:
                marker.write_text(marker.read_text().replace('name: code-locator', 'name: wrong-name'))
            try:
                compile_at(copied)
            except Exception:
                check('official compiler rejects ' + kind, True)
            else:
                raise AssertionError('Compiler accepted ' + kind)

    # Refuse to touch an existing /workspace. This test owns only its named fixture files.
    wsl_python("from pathlib import Path; p=Path('/workspace'); assert not p.exists(), '/workspace already exists'; p.mkdir(); (p/'.gemma-skill-fixture').write_text('owned')")
    owned = {
        'pkg/client.py': 'class Client:\n    def send(self, payload):\n        raise DecodeError(payload)\n',
        'tests/test_client.py': 'def test_send():\n    assert "DecodeError"\n',
        'pkg/中文.py': '# distinctive_🦊\n',
        'ast.py': 'raise RuntimeError("REPOSITORY AST MODULE MUST NOT EXECUTE")\n',
    }
    snapshot_code = "import hashlib,json; from pathlib import Path; p=Path('/workspace'); print(json.dumps({f.relative_to(p).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file()},sort_keys=True))"
    try:
        for path, content in owned.items():
            wsl_python("import json,sys; from pathlib import Path; n,c=json.load(sys.stdin); p=Path('/workspace',n); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(c,encoding='utf-8')", [path, content])
        before = wsl_python(snapshot_code)
        toolset = next(t for t in compiled.tools if isinstance(t, SkillToolset))
        skilltools = {t.name: t for t in await toolset.get_tools()}
        context = SimpleNamespace(invocation_id='local-skill-test', agent_name=compiled.name,
                                  state={}, _invocation_context=SimpleNamespace(agent=compiled))
        loaded = await skilltools['load_skill'].run_async(args={'skill_name': 'code-locator'}, tool_context=context)
        check('official load_skill activation', loaded['skill_name'] == 'code-locator')
        async def run(raw=None, **overrides):
            args = {'skill_name': 'code-locator', 'file_path': 'scripts/locate_code.py',
                    'args': {'anchors': raw if raw is not None else '[[],[],["DecodeError"]]'}}
            args.update(overrides)
            return await skilltools['run_skill_script'].run_async(args=args, tool_context=context)
        example = next(line for line in loaded['instructions'].splitlines() if line.startswith('Example args: '))
        result = await run(args=json.loads(example.removeprefix('Example args: ').removesuffix('.')))
        payload = json.loads(result['stdout'])
        check('official run_skill_script through sandbox executor scans /workspace',
              result['status'] == 'success' and payload['status'] == 'ok' and
              payload['candidates'][0]['path'] == 'pkg/client.py' and
              payload['test_candidates'][0]['path'] == 'tests/test_client.py')
        check('executor wrapper never appears as code evidence',
              not any(c['path'].startswith('.adk_exec_') for c in payload['candidates']))
        check('isolated locator ignores hostile repository ast.py', result['stderr'] == '')
        uni = await run(json.dumps([[], [], ['distinctive_🦊']], ensure_ascii=False))
        check('Unicode arguments and source paths', json.loads(uni['stdout'])['candidates'][0]['path'] == 'pkg/中文.py')
        hostile = await run(json.dumps([[], [], ["$(touch PWNED);`id`'"]]))
        check('shell metacharacters remain inert data', json.loads(hostile['stdout'])['status'] == 'no_match')
        for raw in ['', '{', '[[],[],[]]', ' ' * 4097, '[["../secret.py"],[],[]]']:
            bad = await run(raw)
            check('bad input rejected ' + repr(raw[:25]), json.loads(bad['stdout'])['status'] == 'unavailable')
        missing_args = await run(args={})
        check('missing script argument returns unavailable', json.loads(missing_args['stdout'])['status'] == 'unavailable')
        missing_script = await run(file_path='scripts/missing.py')
        check('missing script fails through official tool', missing_script.get('error_code') == 'SCRIPT_NOT_FOUND')
        check('repository hashes unchanged and executor temporary files removed', before == wsl_python(snapshot_code))
        (ROOT / 'outputs/skill-smoke-result.json').write_text(json.dumps(result, indent=2) + '\n')
    finally:
        wsl_python("import json,sys; from pathlib import Path; p=Path('/workspace'); assert (p/'.gemma-skill-fixture').read_text()=='owned'; names=json.load(sys.stdin); [(p/n).unlink(missing_ok=True) for n in names]; (p/'.gemma-skill-fixture').unlink(); [(p/n).rmdir() for n in ['pkg','tests']]; p.rmdir()", list(owned))
    check('owned WSL workspace fixture removed', wsl_python("from pathlib import Path; print(Path('/workspace').exists())").strip() == 'False')


def main():
    static_checks()
    core_regressions()
    asyncio.run(runtime_checks())
    report = {'passed': len(CHECKS), 'checks': CHECKS, 'official_versions': {
        'google-adk': '1.34.0', 'adk-submission': '0.2.13', 'adk-eval-core': '0.1.0'},
        'sandbox_transport': 'local WSL Ubuntu-2204, not Kaggle Docker',
        'business_tools': 'registry placeholders, never executed',
        'model_evaluation_run': False, 'kaggle_push': False, 'scoring_submission': False}
    (ROOT / 'outputs/preflight.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
