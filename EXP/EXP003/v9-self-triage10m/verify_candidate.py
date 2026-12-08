"""Check package scope, removed overrides, official compilation and skill transport.

No model inference, Kaggle push, grading or hidden-task execution is performed.
"""
import ast
import asyncio
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import yaml

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[2]
CHECKS = []


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


builder = load_module('v9_builder', ROOT / 'build_candidate.py')


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    CHECKS.append(name)
    print('PASS:', name, flush=True)


def validate_files(files):
    before, expected = builder.candidate_files()
    assert set(files) == set(before)
    assert yaml.safe_load(files['eval_config.yaml']) == {'evaluation': {'max_time_minutes': 10}}
    sampling = {'temperature': 0.2, 'top_p': 0.95,
                'thinking_config': {'include_thoughts': True}}
    for name in ('configs/sampling.yaml', 'configs/analyzer_sampling.yaml'):
        assert yaml.safe_load(files[name]) == sampling
    for name in ('agent.yaml', 'code_analyzer.yaml', 'prompts/code_analyzer.md',
                 'skills/code-locator/scripts/locate_code.py'):
        assert files[name] == before[name]
    prompt = files['prompts/system.md'].decode()
    assert prompt == builder.PROMPT
    assert prompt.index('Before calling any tool') < prompt.index('Load the code-locator skill')
    assert 'without loading the skill or calling the analyzer' in prompt
    assert 'Do not use file count, function count, or patch size as hard difficulty gates.' in prompt
    assert 'Classify EASY only when you have high confidence in success' in prompt
    assert 'remaining task budget' in prompt and 'abandon the task promptly' in prompt
    assert 'discard any such edits before submitting a task you abandon' in prompt
    assert 'one existing implementation file' not in prompt
    assert 'one function or two tightly related functions' not in prompt
    assert files['skills/code-locator/SKILL.md'] == expected['skills/code-locator/SKILL.md']
    assert 'only after initial task-only triage' in files['skills/code-locator/SKILL.md'].decode()


def static_checks():
    raw = (ROOT / 'submission.zip').read_bytes()
    manifest = json.loads((ROOT / 'outputs/manifest.json').read_text(encoding='utf-8'))
    with zipfile.ZipFile(ROOT / 'submission.zip') as archive:
        check('ZIP CRC, unique safe nine-file inventory', archive.testzip() is None
              and len(archive.namelist()) == len(set(archive.namelist())) == 9
              and all(not n.startswith('/') and '..' not in Path(n).parts for n in archive.namelist()))
        files = {n: archive.read(n) for n in archive.namelist()}
    validate_files(files)
    check('only explicit task budget is ten minutes; no custom token caps', True)
    check('autonomous triage precedes tools and retains verified repair or abandonment', True)
    check('skill instructions agree with new early-exit ordering', True)
    check('model, AgentTool, analyzer prompt and locator script remain byte-identical', True)
    check('exactly five authorized files changed', manifest['changed_files'] == [
        'configs/analyzer_sampling.yaml', 'configs/sampling.yaml', 'eval_config.yaml',
        'prompts/system.md', 'skills/code-locator/SKILL.md'])
    check('ZIP, source and per-file manifest hashes match', all(
        (ROOT / 'submission' / n).read_bytes() == data and
        hashlib.sha256(data).hexdigest() == manifest['files'][n] for n, data in files.items()))
    check('deterministic package and archive hash', builder.package(files) == raw
          and hashlib.sha256(raw).hexdigest() == manifest['zip_sha256'])
    check('V8 frozen archive preserved', hashlib.sha256(
        (builder.BASE / 'submission.zip').read_bytes()).hexdigest() == builder.BASE_SHA256)
    mutations = [
        ('tool-call cap', 'eval_config.yaml', b'evaluation:\n  max_time_minutes: 10\n  max_tool_calls: 40\n'),
        ('turn cap', 'eval_config.yaml', b'evaluation:\n  max_time_minutes: 10\n  max_turns: 100\n'),
        ('command cap', 'eval_config.yaml', b'evaluation:\n  max_time_minutes: 10\n  timeout_seconds: 600\n'),
        ('wrong time cap', 'eval_config.yaml', b'evaluation:\n  max_time_minutes: 12\n'),
        ('output cap', 'configs/sampling.yaml', files['configs/sampling.yaml'] + b'max_output_tokens: 8192\n'),
        ('thinking cap', 'configs/analyzer_sampling.yaml', files['configs/analyzer_sampling.yaml'].replace(
            b'thinking_config:\n', b'thinking_config:\n  thinking_budget: 1024\n')),
        ('lost initial triage', 'prompts/system.md', files['prompts/system.md'].replace(
            b'Before calling any tool', b'After calling the locator')),
        ('changed locator', 'skills/code-locator/scripts/locate_code.py', files['skills/code-locator/scripts/locate_code.py'] + b'\n# unexpected change\n'),
        ('stale skill description', 'skills/code-locator/SKILL.md', builder.candidate_files()[0]['skills/code-locator/SKILL.md']),
    ]
    for name, target, data in mutations:
        modified = copy.copy(files)
        modified[target] = data
        try:
            validate_files(modified)
        except AssertionError:
            check('reject unauthorized regression: ' + name, True)
        else:
            raise AssertionError('Regression accepted: ' + name)


def official_default_checks():
    # Execute only the organizer's cached limits factory and its constants.
    # Other imports and module-level side effects are deliberately excluded.
    import adk_submission as adk
    source = PROJECT / 'EXP/EXP008/outputs/official-source/swegemma/config.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    names = {'MAX_SUBMISSION_SIZE_BYTES', 'ALLOWED_SUBMISSION_EXTENSIONS', 'ALLOWED_ADAPTER_EXTENSIONS'}
    nodes = [node for node in tree.body if isinstance(node, ast.AnnAssign)
             and isinstance(node.target, ast.Name) and node.target.id in names]
    nodes += [node for node in tree.body if isinstance(node, ast.FunctionDef)
              and node.name == 'build_submission_limits']
    assert len(nodes) == 4
    namespace = {name: getattr(adk, name) for name in ('SubmissionLimits', 'GenerationConstraints', 'NumericRange')}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), namespace)
    limits, constraints = namespace['build_submission_limits']()
    models = adk.ModelRegistry()
    model = 'gemma-4-31b-it-qat-w4a16-ct'
    models.register(model, model)
    tools = {}
    for name in ('run_command', 'read_file', 'edit_file', 'write_file', 'get_status',
                 'submit_patch', 'get_code_neighbors', 'search_similar_code', 'get_code_subgraph'):
        def placeholder():
            raise AssertionError('This compatibility check never executes business tools')
        placeholder.__name__ = name
        tools[name] = placeholder
    compiled = adk.compile_submission(ROOT / 'submission', tool_registry=tools,
        model_registry=models, limits=limits, generation_constraints=constraints)
    from google.adk.tools.agent_tool import AgentTool
    analyzer = next(t.agent for t in compiled.tools if isinstance(t, AgentTool))
    effective = {}
    for agent in (compiled, analyzer):
        cfg = agent.generate_content_config
        effective[agent.name] = cfg.model_dump(exclude_none=True)
        check('official defaults restored for ' + agent.name,
              cfg.max_output_tokens == 16384 and cfg.thinking_config.thinking_budget == 4096
              and cfg.thinking_config.include_thoughts is True
              and cfg.temperature == 0.2 and cfg.top_p == 0.95)
    result = {
        'evidence_type': 'local official compiler plus cached organizer limits factory',
        'source': str(source.relative_to(PROJECT)),
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'effective_generation_configs': effective,
        'submission_evaluation': {'max_time_minutes': 10},
        'documented_scorer_fallbacks': {'max_tool_calls': 100, 'max_turns': 500, 'timeout_seconds': 300},
        'documented_scorer_fallback_source': '.kaggle_tmp/weekly-2026-11-14/official/HARNESS_README.md sections 7.1 and 7.2',
        'hidden_runtime_defaults_verified': False,
    }
    (ROOT / 'outputs/effective-defaults.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


def main():
    static_checks()
    official_default_checks()
    # Reuse the already-tested transport, retargeting all candidate paths to V9.
    runtime = load_module('v8_skill_transport', builder.BASE / 'verify_candidate.py')
    runtime.ROOT = ROOT
    runtime.SUB = ROOT / 'submission'
    asyncio.run(runtime.runtime_checks())
    CHECKS.extend(runtime.CHECKS)
    report = {'passed': len(CHECKS), 'checks': CHECKS,
        'model_evaluation_run': False, 'kaggle_push': False, 'scoring_submission': False,
        'business_tools': 'registry placeholders, never executed',
        'sandbox_transport': 'local WSL Ubuntu-2204, not Kaggle Docker',
        'official_versions': {'google-adk': '1.34.0', 'adk-submission': '0.2.13', 'adk-eval-core': '0.1.0'}}
    (ROOT / 'outputs/preflight.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
