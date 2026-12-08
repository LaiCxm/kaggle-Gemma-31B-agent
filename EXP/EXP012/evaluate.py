"""Eight held-out tasks, EXP011 final LoRA, official sandbox/tools/verifier.

The conversation loop deliberately has no per-task timer, call/turn ceiling,
command timeout, request timeout, or output-token budget. Native context size
and the Kaggle session lifetime still apply. GPU execution is Kaggle-only.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
WORK = Path('/kaggle/working/exp012')
MODEL = 'gemma-4-31b-it-qat-q4_0-unquantized'
ADAPTER = 'exp011_easy13'
ADAPTER_SHA = '1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562'
TASK_IDS = ('fastapi_14372', 'fastapi_11194', 'rich_3718', 'rich_3894',
            'requests_6592', 'fastapi_13207', 'requests_6589', 'fastapi_14297')
PUBLIC_KEYS = ('instance_id', 'repo', 'base_commit', 'problem_statement', 'hints_text')


def log(event, **values):
    print(json.dumps(dict(event=event, **values), ensure_ascii=False), flush=True)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8') as out:
        json.dump(value, out, indent=2, ensure_ascii=False)
        out.write('\n'); out.flush(); os.fsync(out.fileno())
    temporary.replace(path)


def append(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(value, ensure_ascii=False) + '\n')
        out.flush(); os.fsync(out.fileno())


def sha(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024**2), b''):
            result.update(block)
    return result.hexdigest()


def selected_tasks(path):
    rows = [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]
    selected = {}
    for row in rows:
        if row['instance_id'] in TASK_IDS:
            if row['instance_id'] in selected:
                raise ValueError('Duplicate task: ' + row['instance_id'])
            selected[row['instance_id']] = {key: row.get(key, '') for key in PUBLIC_KEYS}
    if set(selected) != set(TASK_IDS):
        raise ValueError('Expected exactly the eight held-out tasks')
    return [selected[iid] for iid in TASK_IDS]


def task_prompt(task):
    text = f"You are evaluating a software engineering task for repository {task['repo']}.\n\nProblem Statement:\n{task['problem_statement']}"
    if task.get('hints_text'):
        text += '\n\nHints:\n' + task['hints_text']
    return text


def dispatch(tools, call):
    try:
        name = call['function']['name']
        args = call['function']['arguments']
        args = json.loads(args) if isinstance(args, str) else args
        if not isinstance(args, dict):
            raise ValueError('Tool arguments must be an object')
        if name not in tools:
            raise ValueError('Unknown tool: ' + name)
        return tools[name](**args)
    except Exception as exc:
        return {'status': 'error', 'error_type': type(exc).__name__, 'error_message': str(exc)}


def conversation(client, task, tools, submitted, event_path, record, persist):
    policy = json.loads((HERE/'policy.json').read_text(encoding='utf-8'))
    messages = [{'role': 'system', 'content': policy['system']},
                {'role': 'user', 'content': task_prompt(task)}]
    append(event_path, {'type': 'initial', 'messages': messages, 'tools': policy['tools']})
    started = time.perf_counter()
    while True:
        record['model_requests'] += 1
        persist()
        t0 = time.perf_counter()
        # No max_tokens/max_completion_tokens/timeout/stop or turn/call cap.
        result = client.chat.completions.create(
            model=ADAPTER, messages=messages, tools=policy['tools'], tool_choice='auto',
            temperature=0.2, top_p=0.95, seed=20261119,
            extra_body={'chat_template_kwargs': {'enable_thinking': False}})
        response = result.model_dump(mode='json', exclude_none=True)
        record['model_seconds'] += time.perf_counter()-t0
        record['model_turns'] += 1
        usage = response.get('usage') or {}
        for key in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
            record[key] += int(usage.get(key) or 0)
        append(event_path, {'type': 'model', 'turn': record['model_turns'],
                            'elapsed_seconds': time.perf_counter()-started, 'response': response})
        choice = response['choices'][0]
        message = choice['message']
        # Do not feed provider-only response metadata back into native templates.
        assistant = {'role': 'assistant', 'content': message.get('content') or ''}
        calls = message.get('tool_calls') or []
        if calls:
            assistant['tool_calls'] = calls
        messages.append(assistant)
        persist()
        if not calls:
            record['termination'] = 'context_or_generation_limit' if choice.get('finish_reason') == 'length' else 'model_finished_without_submit'
            return messages
        for call in calls:
            record['tool_calls'] += 1
            append(event_path, {'type': 'tool_started', 'step': record['tool_calls'], 'call': call,
                                'elapsed_seconds': time.perf_counter()-started})
            persist()
            t0 = time.perf_counter()
            observation = dispatch(tools, call)
            record['tool_seconds'] += time.perf_counter()-t0
            append(event_path, {'type': 'tool_finished', 'step': record['tool_calls'],
                                'elapsed_seconds': time.perf_counter()-started, 'observation': observation})
            messages.append({'role': 'tool', 'tool_call_id': call['id'],
                             'content': json.dumps(observation, ensure_ascii=False)})
            persist()
            # Submission is terminal; never execute later calls from the same response.
            if submitted():
                record['termination'] = 'submit_patch'
                return messages


def summarize(directory):
    rows = []
    for iid in TASK_IDS:
        path = directory/'records'/f'{iid}.json'
        if path.exists():
            rows.append(json.loads(path.read_text(encoding='utf-8')))
    complete = [row for row in rows if row.get('status') in {'PASS', 'FAIL', 'ERROR'}]
    passed = sum(row['status'] == 'PASS' for row in complete)
    # Fixed cohort denominator: missing/error/no-patch cases never disappear.
    summary = dict(expected_tasks=len(TASK_IDS), recorded_tasks=len(rows), completed_tasks=len(complete),
                   passes=passed, success_fraction=passed/len(TASK_IDS),
                   remaining=[iid for iid in TASK_IDS if iid not in {r['instance_id'] for r in complete}],
                   statuses={iid: next((r.get('status') for r in rows if r['instance_id']==iid), 'PENDING') for iid in TASK_IDS},
                   status='COMPLETE' if len(complete)==len(TASK_IDS) else 'PARTIAL',
                   metric_scope='Official public-task verify_task; eight-task fraction, not leaderboard score')
    save(directory/'summary.json', summary)
    columns = ['instance_id', 'status', 'setup_seconds', 'agent_seconds', 'model_turns', 'model_requests',
               'tool_calls', 'model_seconds', 'tool_seconds', 'verification_seconds', 'total_seconds',
               'termination', 'patch_bytes', 'prompt_tokens', 'completion_tokens', 'error']
    with (directory/'task_metrics.csv').open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=columns, extrasaction='ignore')
        writer.writeheader(); writer.writerows(rows)
    return summary


def verdict(patch, resolved, exit_code):
    if patch.strip() and resolved and exit_code == 0:
        return 'PASS'
    return 'ERROR' if exit_code == -1 else 'FAIL'


def worker(iid, data):
    from openai import OpenAI
    from adk_submission import ModelRegistry
    from swegemma.budget import EvaluationBudget, HarnessLimits
    from swegemma.config import EvalConfig
    from swegemma.context import SwegemmaContext
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness import container_setup as setup
    from swegemma.harness.verification import verify_task, strip_protected_files_from_patch
    from swegemma.models import Task
    from swegemma.sandbox.subprocess import SubprocessManager

    task_row = next(r for r in json.loads((WORK/'tasks.public.json').read_text()) if r['instance_id']==iid)
    task = Task(**task_row)
    started = time.perf_counter()
    record_path = WORK/'records'/f'{iid}.json'
    record = dict(instance_id=iid, repo=task.repo, base_commit=task.base_commit, status='SETTING_UP',
                  adapter_sha256=ADAPTER_SHA, model_requests=0, model_turns=0, tool_calls=0,
                  model_seconds=0., tool_seconds=0., prompt_tokens=0, completion_tokens=0, total_tokens=0,
                  setup_seconds=None, agent_seconds=None, verification_seconds=None,
                  termination=None, error=None, patch_bytes=0)
    ctx = None; sandbox_id = None
    manager = SubprocessManager(timeout_seconds=None)
    config = EvalConfig(tasks_path=data/'tasks.jsonl', snapshots_dir=data/'snapshots', results_dir=WORK,
                        submission_dir=HERE, models=ModelRegistry(), sandbox='subprocess', wheels_dir=data/'wheels',
                        budget=EvaluationBudget(time_minutes=None),
                        harness=HarnessLimits(command_timeout_seconds=None, verification_timeout_seconds=None))
    def persist():
        if ctx is not None and ctx.agent_start_time is not None:
            record['agent_seconds'] = ctx.agent_elapsed_seconds
        record['total_seconds'] = time.perf_counter()-started
        save(record_path, record)
    persist()
    try:
        snapshot, base, delta = resolve_task_snapshot_paths(data/'snapshots', iid, task.repo)
        sandbox_id = manager.start()
        setup.setup_container_wheels(manager, sandbox_id, config)
        setup.extract_snapshot(manager, sandbox_id, snapshot, base_snapshot_path=base, patch_path=delta)
        setup.setup_git_exclude(manager, sandbox_id)
        setup.install_editable_package(manager, sandbox_id)
        setup.install_test_dependencies(manager, sandbox_id, task.repo, config=config)
        setup.setup_workspace_test_config(manager, sandbox_id, repo=task.repo)
        setup.setup_baseline_commit(manager, sandbox_id, 'baseline')
        ctx = SwegemmaContext(docker_manager=manager, container_id=sandbox_id, task=task,
                              budget=config.budget, harness=config.harness)
        tools = ctx.create_tools()
        tools = {name: tools[name] for name in ('run_command', 'read_file', 'edit_file', 'submit_patch')}
        record['setup_seconds'] = time.perf_counter()-started
        record['status'] = 'SOLVING'; persist()
        ctx.start_agent_session()
        client = OpenAI(base_url='http://127.0.0.1:8000/v1', api_key='EMPTY', timeout=None, max_retries=0)
        try:
            conversation(client, task_row, tools, lambda: ctx.patch_submitted,
                         WORK/'events'/f'{iid}.jsonl', record, persist)
        except Exception as exc:
            record['termination'] = 'model_or_runtime_error'
            record['error'] = f'{type(exc).__name__}: {exc}'
            traceback.print_exc()
        finally:
            ctx.stop_agent_session()
            client.close()
            # Capture partial working patch on natural stop / context failure.
            if ctx.submitted_patch is None:
                manager.exec(sandbox_id, 'cd /workspace && git add -N .')
                diff = manager.exec(sandbox_id, 'cd /workspace && git diff --binary _swegemma_baseline')
                if diff.exit_code:
                    raise RuntimeError('Partial patch capture failed: '+diff.stderr)
                patch = strip_protected_files_from_patch(diff.stdout)
            else:
                patch = ctx.submitted_patch
            (WORK/'patches').mkdir(exist_ok=True)
            (WORK/'patches'/f'{iid}.patch').write_text(patch, encoding='utf-8')
            record['patch_bytes'] = len(patch.encode('utf-8'))
            record['submitted'] = ctx.patch_submitted
            persist()
        manager.stop(sandbox_id); sandbox_id = None
        record['status'] = 'VERIFYING'; persist()
        # Only after freezing the patch do we read the grader specification.
        full = next(json.loads(line) for line in (data/'tasks.jsonl').read_text(encoding='utf-8').splitlines()
                    if line.strip() and json.loads(line)['instance_id']==iid)
        grading_task = Task(**{key: full[key] for key in Task.__dataclass_fields__ if key in full and key!='patch'})
        t0 = time.perf_counter()
        result = asyncio.run(verify_task(manager, config, grading_task, snapshot,
                                        base_snapshot_path=base, patch_path=delta, agent_patch=patch,
                                        agent_error=record['error'], start_time=started))
        record['verification_seconds'] = time.perf_counter()-t0
        raw = result.model_dump(mode='json', exclude={'trace'})
        save(WORK/'verification'/f'{iid}.json', raw)
        record['test_exit_code'] = result.test_exit_code
        record['verifier_error'] = result.error
        # Empty/no-test/infra cases never become PASS even on a zero exit code.
        record['status'] = verdict(patch, result.resolved, result.test_exit_code)
        if result.error:
            record['error'] = result.error
    except BaseException as exc:
        record.update(status='ERROR', error=f'{type(exc).__name__}: {exc}')
        traceback.print_exc()
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
    finally:
        if ctx is not None:
            ctx.stop_agent_session()
        persist()
        if sandbox_id is not None:
            manager.stop(sandbox_id)
    log('TASK_COMPLETE', **record)


def setup_runtime():
    # Reuse the official-wheelhouse installation from the proven EXP008 run.
    import logging
    scope = dict(os=os, Path=Path, logging=logging, subprocess=subprocess, sys=sys, WORK=WORK,
                 log=lambda message: log('RUNTIME', message=message), save_json=save)
    exec((HERE/'runtime_setup.py').read_text(encoding='utf-8'), scope)
    scope['set_environment']()
    scope['install_wheels']()


def runtime_contract_check():
    """Fail before loading 31B if the installed official APIs impose a budget."""
    from adk_submission import ModelRegistry
    from swegemma.budget import EvaluationBudget, HarnessLimits
    from swegemma.config import EvalConfig
    from swegemma.context import SwegemmaContext
    from swegemma.sandbox.subprocess import SubprocessManager
    from swegemma.harness.verification import _validate_junit_xml
    manager = SubprocessManager(timeout_seconds=None)
    config = EvalConfig(tasks_path=HERE/'unused.jsonl', snapshots_dir=HERE, results_dir=WORK,
                        submission_dir=HERE, models=ModelRegistry(),
                        budget=EvaluationBudget(time_minutes=None),
                        harness=HarnessLimits(command_timeout_seconds=None, verification_timeout_seconds=None))
    context = SwegemmaContext(docker_manager=manager, budget=config.budget, harness=config.harness)
    if any(value is not None for value in (context.budget.time_minutes, context.budget.turns,
            context.budget.tool_calls, context.harness.command_timeout_seconds,
            context.harness.verification_timeout_seconds, manager.timeout_seconds)):
        raise RuntimeError('Installed runtime introduced an unexpected resource limit')
    tools = context.create_tools()
    if not {'run_command','read_file','edit_file','submit_patch'} <= set(tools):
        raise RuntimeError('Training tools missing from official runtime')
    valid = '<testsuite tests="1" failures="0" errors="0"><testcase classname="test_demo" name="test_repair"/></testsuite>'
    invalid = '<testsuite tests="0" failures="0" errors="0"/>'
    if not _validate_junit_xml(valid)[0] or _validate_junit_xml(invalid)[0]:
        raise RuntimeError('Official verifier JUnit contract check failed')
    save(WORK/'runtime_contract.json', {'unlimited_budget_verified':True,
         'training_tools_available':True, 'junit_success_and_zero_test_checks':True})


def resolve_inputs():
    models = [p.parent for p in Path('/kaggle/input').rglob('config.json') if f'/{MODEL}/' in p.as_posix().lower()]
    adapters = [p.parent for p in Path('/kaggle/input').rglob('adapter_model.safetensors')
                if p.parent.name=='adapter' and p.parent.parent.name=='exp011']
    data = [p.parent for p in Path('/kaggle/input').rglob('tasks.jsonl') if (p.parent/'snapshots').is_dir()]
    if len(models)!=1 or len(adapters)!=1 or len(data)!=1:
        raise RuntimeError(f'Ambiguous inputs: models={len(models)}, adapters={len(adapters)}, task roots={len(data)}')
    if sha(adapters[0]/'adapter_model.safetensors')!=ADAPTER_SHA:
        raise RuntimeError('Final EXP011 adapter SHA256 mismatch')
    adapter_config = json.loads((adapters[0]/'adapter_config.json').read_text())
    if adapter_config['r']!=8 or adapter_config['lora_alpha']!=4:
        raise RuntimeError('Unexpected adapter configuration')
    return models[0], adapters[0], data[0]


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--worker'); parser.add_argument('--data-dir')
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if args.worker:
        if args.worker not in TASK_IDS:
            raise ValueError('Task is outside the authorized eight-task cohort')
        worker(args.worker, Path(args.data_dir)); return
    setup_runtime()
    runtime_contract_check()
    import torch
    from openai import OpenAI
    from adk_submission import VllmConfig, VllmServer
    if torch.cuda.device_count()!=4 or any('L4' not in torch.cuda.get_device_name(i) for i in range(4)):
        raise RuntimeError('GPU execution requires exactly four NVIDIA L4 GPUs')
    model, adapter, data = resolve_inputs()
    public = selected_tasks(data/'tasks.jsonl')
    save(WORK/'tasks.public.json', public)
    save(WORK/'manifest.json', dict(tasks=TASK_IDS, base_model=str(model), adapter=str(adapter),
         adapter_sha256=ADAPTER_SHA, per_task_seconds=None, max_tool_calls=None, max_turns=None,
         command_timeout_seconds=None, api_timeout=None, output_token_budget=None,
         max_model_len=32768, kaggle_session_seconds=43200, thinking=False,
         gpu_names=[torch.cuda.get_device_name(i) for i in range(4)],
         note='Same unquantized QAT checkpoint used by EXP011; single agent with its four training tools.'))
    summarize(WORK)
    cfg = VllmConfig(model=str(model), tensor_parallel_size=4, dtype='bfloat16',
                     max_model_len=32768, gpu_memory_utilization=0.90, enable_lora=True,
                     tool_call_parser='gemma4', reasoning_parser='gemma4',
                     default_chat_template_kwargs={'enable_thinking':False},
                     limit_mm_per_prompt='{"image":0,"audio":0,"video":0}',
                     startup_timeout=1800, extra_args=['--enforce-eager', '--max-num-seqs','1',
                     '--max-num-batched-tokens','8192', '--generation-config','vllm'])
    server = VllmServer(cfg, lora_modules={ADAPTER:adapter})
    server.log_path = str(WORK/'model_server.log')
    save(WORK/'server_command.json', server.build_cmd())
    try:
        log('MODEL_START', base=str(model), adapter_sha256=ADAPTER_SHA)
        server.start()
        client = OpenAI(base_url=server.base_url, api_key='EMPTY', timeout=None, max_retries=0)
        served = client.models.list().model_dump(mode='json')
        save(WORK/'served_models.json', served)
        if ADAPTER not in {row['id'] for row in served['data']}:
            raise RuntimeError('Adapter not advertised by inference server')
        client.close()
        log('MODEL_READY', adapter=ADAPTER)
        for iid in TASK_IDS:
            target = WORK/'records'/f'{iid}.json'
            if target.exists() and json.loads(target.read_text()).get('status') in {'PASS','FAIL','ERROR'}:
                continue
            log('TASK_START', instance_id=iid)
            logs = WORK/'worker_logs'; logs.mkdir(exist_ok=True)
            with (logs/f'{iid}.log').open('w', encoding='utf-8') as out:
                completed = subprocess.run([sys.executable,'-u',str(Path(__file__).resolve()),
                            '--worker',iid,'--data-dir',str(data)], stdout=out, stderr=subprocess.STDOUT)
            if completed.returncode or not target.exists():
                old = json.loads(target.read_text()) if target.exists() else {'instance_id':iid}
                old.update(status='ERROR', error=f'Worker exit {completed.returncode}; see worker log')
                save(target,old)
            summary = summarize(WORK)
            log('PROGRESS', **summary)
            if not server.is_healthy():
                raise RuntimeError('Inference server became unavailable; prior results retained')
    finally:
        server.stop(); summarize(WORK)


if __name__=='__main__':
    try:
        main()
    except BaseException as exc:
        save(WORK/'fatal_error.json', {'error':f'{type(exc).__name__}: {exc}'})
        raise
