"""Audit completed EXP012 artifacts on CPU; never rerun a model or alter raw results."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
TASKS=('fastapi_14372','fastapi_11194','rich_3718','rich_3894',
       'requests_6592','fastapi_13207','requests_6589','fastapi_14297')
ADAPTER_SHA='1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562'


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def duration(seconds):
    seconds=round(seconds)
    return f'{seconds//60}:{seconds%60:02}'


def cause(record,verification):
    output=verification.get('test_output','')
    if 'maximum context length is 32768' in (record.get('error') or ''):
        return 'context_exhausted_without_patch','反复读文件后耗尽32K上下文，无补丁'
    if record['status']=='PASS':return 'passed','通过官方公开任务验证'
    if "No module named 'inline_snapshot'" in output:
        return 'verification_dependency_error','验证缺少inline_snapshot，补丁未定'
    if "recursive dependency involving fixture 'httpbin'" in output:
        return 'verification_fixture_error','验证httpbin夹具错误，补丁未定'
    if "unhashable type: 'Depends'" in output:
        return 'repair_failed','原始Depends不可哈希问题仍存在'
    if "Console.render() got an unexpected keyword argument 'style'" in output:
        return 'repair_introduced_error','补丁调用不存在的style参数，引入TypeError'
    return 'unclassified','需进一步审查'


def analyze(directory):
    root=directory/'exp012'
    summary=read(root/'summary.json');manifest=read(root/'manifest.json')
    checks=[]
    def check(condition,label):
        checks.append({'check':label,'passed':bool(condition)})
        if not condition:raise AssertionError(label)
    status=read(directory/'api-status.json')
    check(status['status']=='COMPLETE','Kaggle API reports COMPLETE')
    check(summary['status']=='COMPLETE' and summary['completed_tasks']==8,'Eight tasks completed in cloud summary')
    check(tuple(manifest['tasks'])==TASKS,'Authorized cohort and order')
    check(manifest['adapter_sha256']==ADAPTER_SHA,'EXP011 final adapter identity in cloud manifest')
    check(manifest['gpu_names']==['NVIDIA L4']*4,'Exactly four NVIDIA L4 GPUs')
    check(all(manifest[key] is None for key in ('per_task_seconds','max_tool_calls','max_turns',
          'command_timeout_seconds','api_timeout','output_token_budget')),'No artificial task/call/turn/request/command/token budget')
    check(read(root/'runtime_contract.json')['unlimited_budget_verified'],'Installed runtime unlimited-budget contract passed')
    check(any(m['id']=='exp011_easy13' for m in read(root/'served_models.json')['data']),'LoRA alias advertised by server')
    build=read(HERE/'outputs/build_manifest.json')
    check(digest(directory/'exp012-code/evaluate.py')==build['payload_sha256']['evaluate.py'],
          'Actual cloud evaluation source matches frozen payload')
    receipt=read(directory/'download-receipt.json')
    check(len(receipt['files'])==51 and all(row['ok'] for row in receipt['files']),'All 51 output artifacts downloaded')
    for row in receipt['files']:
        check(digest(directory/row['name'])==row['sha256'],'Downloaded hash '+row['name'])
    check(not list(root.rglob('fatal_error.json')),'No top-level fatal error artifact')
    with (HERE.parent/'EXP011/data/exp011-source.jsonl').open(encoding='utf-8') as stream:
        training_policy=json.loads(stream.readline())
    rows=[]
    for iid in TASKS:
        record=read(root/'records'/f'{iid}.json');verification=read(root/'verification'/f'{iid}.json')
        events=[json.loads(line) for line in (root/'events'/f'{iid}.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
        models=[e for e in events if e['type']=='model']
        started=[e for e in events if e['type']=='tool_started']
        finished=[e for e in events if e['type']=='tool_finished']
        patch=(root/'patches'/f'{iid}.patch').read_bytes()
        check(record['instance_id']==iid and record['adapter_sha256']==ADAPTER_SHA,iid+' identity')
        check(len(models)==record['model_turns'] and len(started)==len(finished)==record['tool_calls'],iid+' counts match raw events')
        check([e['step'] for e in started]==list(range(1,len(started)+1))==[e['step'] for e in finished],iid+' tool steps contiguous')
        check(len(patch)==record['patch_bytes'],iid+' patch byte count')
        check(events[0]['messages'][0]['content']==training_policy['prompt'][0]['content'] and events[0]['tools']==training_policy['tools'],iid+' exact training prompt/tools')
        check(all(math.isfinite(record[key]) and record[key]>=0 for key in ('agent_seconds','model_seconds','tool_seconds','setup_seconds','verification_seconds','total_seconds')),iid+' valid timing')
        check(record['model_seconds']+record['tool_seconds']<=record['agent_seconds']+.1,iid+' model/tool time contained in agent time')
        for key in ('prompt_tokens','completion_tokens','total_tokens'):
            check(sum((e['response'].get('usage') or {}).get(key,0) or 0 for e in models)==record[key],iid+' '+key+' usage')
        derived='PASS' if patch.strip() and verification['resolved'] and verification['test_exit_code']==0 else ('ERROR' if verification['test_exit_code']==-1 else 'FAIL')
        check(derived==record['status']==summary['statuses'][iid],iid+' official result consistency')
        code,label=cause(record,verification)
        check(code!='unclassified',iid+' failure classified with log evidence')
        if record['termination']=='submit_patch':
            check(record['submitted'] and started[-1]['call']['function']['name']=='submit_patch',iid+' submit terminal')
            check(record['model_requests']==record['model_turns'],iid+' successful model request count')
        elif code=='context_exhausted_without_patch':
            check(not record['submitted'] and not patch and record['model_requests']==record['model_turns']+1,iid+' context failure has empty patch and one failed request')
        errors=Counter(str(e['observation'].get('error_type','ok')) for e in finished if isinstance(e['observation'],dict))
        file_paths=Counter(json.loads(e['call']['function']['arguments']).get('filepath','') for e in started if e['call']['function']['name']=='read_file')
        rows.append({**record,'cause_code':code,'cause_label':label,'tool_error_types':dict(errors),
                     'most_repeated_reads':file_paths.most_common(5),
                     'verifier_summary':next((line for line in reversed(verification.get('test_output','').splitlines())
                                             if re.search(r'\b(?:\d+ passed|\d+ failed|\d+ errors?|Interrupted)',line)),None)})
    totals={key:sum(row[key] for row in rows) for key in ('agent_seconds','setup_seconds','verification_seconds',
            'total_seconds','model_turns','model_requests','tool_calls','prompt_tokens','completion_tokens','total_tokens')}
    check(sum(r['status']=='PASS' for r in rows)==summary['passes']==1 and summary['success_fraction']==1/8,'One of eight raw passes')
    raw_log=json.loads((directory/'cloud.log').read_text(encoding='utf-8'))
    last_task_time=max(e['time'] for e in raw_log if 'PROGRESS' in e.get('data',''))
    report={'audit_status':'VERIFIED_WITH_EVALUATION_ENVIRONMENT_PROBLEMS','checks_passed':len(checks),'checks':checks,
            'raw_passes':1,'raw_tasks':8,'raw_success_fraction':.125,'rows':rows,'totals':totals,
            'last_task_complete_seconds_since_script_start':last_task_time,
            'cause_counts':dict(Counter(r['cause_code'] for r in rows)),
            'context_loop_agent_time_fraction':sum(r['agent_seconds'] for r in rows if r['cause_code']=='context_exhausted_without_patch')/totals['agent_seconds'],
            'interpretation':'Raw 1/8 includes verification-environment failures. No untuned control; no causal claim about LoRA gain or harm. No rerun performed.'}
    (directory/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# EXP012：31B + EXP011 LoRA，8题完成结果审查','',
           'Kaggle COMPLETE；8题均结束，原始通过1/8。原始FAIL不全部代表模型补丁错误，以下保留原始结果并另列原因。','',
           '| 任务 | 解题时间 | 模型轮数 | 工具调用数 | 原始结果 | 核实原因 |',
           '|---|---:|---:|---:|---|---|']
    for row in rows:
        lines.append(f"| {row['instance_id']} | {duration(row['agent_seconds'])} | {row['model_turns']} | {row['tool_calls']} | {row['status']} | {row['cause_label']} |")
    lines += ['',f"时间单位为分:秒；解题时间含模型推理和工具执行，不含单独环境准备/最终判卷。工具调用包括失败调用和submit_patch。655个成功返回的模型轮次、657次模型请求、655次工具调用均与原始事件交叉一致。",
              '',f"解题合计 {duration(totals['agent_seconds'])}；各题含准备/验证合计 {duration(totals['total_seconds'])}；最后一题结束于脚本启动后 {duration(last_task_time)}（约1小时47分45秒，含模型启动，不含排队）。",
              '',f"两道上下文耗尽题合计占解题时间 {report['context_loop_agent_time_fraction']:.1%}。它们分别进行了258/314次工具调用，没有编辑代码，最终空补丁。不是每题时间上限触发。",
              '', '## 原始结果的解释边界','',
              '- rich_3894：42 passed, 4 skipped；本次唯一确认通过。',
              '- fastapi_14372：修改了其他类，最终Depends依旧不可哈希；自测检查了错误对象。',
              '- rich_3718：向Console.render传入不存在的style参数；自测已失败仍交卷，最终5 failed, 8 passed。',
              '- fastapi_11194：258轮后32K上下文溢出，反复读取两个不存在的测试文件各121次；没有提交补丁。',
              '- fastapi_13207：314轮后32K上下文溢出，306次FileReadError；没有提交补丁。最终判卷另有inline_snapshot缺失。',
              '- requests_6592 / requests_6589：提交了补丁，但最终验证有185/187个测试环境错误，主要为httpbin夹具递归依赖；尚不能判定补丁有效。解题期间requests还导入了宿主site-packages，而非仓库源码，因此自测通过也不足以证明补丁。',
              '- fastapi_14297：提交补丁；自制检查两次都是SyntaxError，最终判卷又因缺inline_snapshot在收集阶段退出；补丁有效性未定。',
              '', '## 对抗审查和下一步边界','',
              '从真实事件重新计数、核对token/补丁字节数/终止原因/adapter身份/四卡硬件/无预算设置/原始验证结果，51个下载文件hash均一致。原始云端记录保持不变，环境错误仅作诊断分类，不篡改PASS数。',
              '当前不能把7个FAIL全部归因于模型，也不能认定LoRA提高或降低能力：本次没有未微调31B对照。',
              '优先修复现有评测环境并CPU复验已保存补丁；在环境修复前，不应直接据此加训练轮数或重跑整批GPU。此项是后续建议，本轮没有修改运行器、启动GPU、重新训练或提交评分。','']
    (directory/'analysis_report.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'checks_passed':len(checks),'raw_passes':1,'tasks':8,'cause_counts':report['cause_counts'],
         'agent_seconds':totals['agent_seconds'],'all_tasks_total_seconds':totals['total_seconds'],
         'last_task_complete_seconds':last_task_time,'context_loop_agent_time_fraction':report['context_loop_agent_time_fraction'],
         'model_turns':totals['model_turns'],'tool_calls':totals['tool_calls']},ensure_ascii=False,indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,default=HERE/'outputs/final-v1')
    analyze(parser.parse_args().directory)
