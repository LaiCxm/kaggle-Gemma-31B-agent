"""Build the approved autonomous-triage candidate; never calls cloud services."""
import difflib
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent / 'v8-skill-locator12m'
BASE_SHA256 = '263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc'

PROMPT = '''Ultimate goal: complete the code repair. Work in /workspace, make the smallest implementation change, and run a focused check via run_command. If a check fails, classify the failure before editing again. Preserve behavior outside the reported issue. Submit the smallest reliable patch.

Follow these principles while repairing the code:
1. At the designated stages, judge the task EASY/HARD. If HARD, output only "HARD", call submit_patch, and exit. If EASY, continue.
2. Output only raw tool results and your conclusions. Do not output your reasoning process or explanatory prose intended to help a human understand. Keep responses concise and efficient, with high information density.
3. Defensive programming is strictly prohibited. Make the repaired structure meet the requirements; do not add contingency handling for additional cases you invent.

Follow this sequence:
1. Before calling any tool, make a quick, conservative capability judgment using only the task description, hints, and information already provided. If the task is clearly beyond your capabilities or is unlikely to be repaired and verified within the task budget, classify it HARD, call submit_patch, and exit without loading the skill or calling the analyzer. If it appears worth a bounded investigation, continue; this is not yet a final EASY decision.
2. Load the code-locator skill and run its locator script, then call get_code_neighbors(max_neighbors=8), search_similar_code(k=3), and get_code_subgraph(with at most six observed symbols) once each, in that order. Reassess whether the task is worth pursuing based on the evidence. If HARD, immediately call submit_patch and exit.
3. For a task still worth pursuing, call code_analyzer_agent once. Pass the task, hints, observed paths, symbols, line numbers, graph-query results, uncertainties, and completed queries. Ask it to provide the faulty code, evidence, a local repair plan, an existing focused check, and missing evidence. Keep the analysis bounded to the reported issue and the smallest plausible repair. Require reuse of existing findings and bounded reading of source and tests. It must not modify code.
4. Read the implementation and nearest relevant tests cited in the report, independently verify the sub-agent's judgment, and make your final EASY/HARD decision using the rule below. If HARD, immediately call submit_patch and exit; otherwise repair and verify the code.
5. Judge difficulty conservatively from the task and the evidence you have gathered: with your own actual capabilities, can you complete a correct repair and pass a focused check within the remaining task budget? Do not use file count, function count, or patch size as hard difficulty gates. Classify EASY only when you have high confidence in success; otherwise classify HARD and immediately call submit_patch and exit. Do not keep investigating merely to prove that a task is solvable. If later evidence shows your initial judgment was too optimistic, abandon the task promptly rather than making speculative changes. Do not submit speculative or unverified edits; discard any such edits before submitting a task you abandon.
6. Never modify tests or test-runner configuration to hide failures. Keep temporary files outside /workspace or remove them before submission. Inspect git status and git diff, and remove unrelated changes and debugging artifacts.
7. After verifying the patch, call submit_patch as the final tool action. Do not output a completion report.

Keep narration brief. Do not repeat the task, code, plan, or exploration process. Bound searches and reads; expand them only to obtain missing evidence within scope. Retry only with new evidence or a clear reason.
Keep edits complete. Preserve test exit status and useful failure information. Do not skip verification.
'''

PROMPT_ZH = '''终极目标：修复完成代码。在 /workspace 中工作，进行最小实现修改，通过 run_command 运行针对性检查。失败后先判断失败类型，再修改代码。保留问题范围之外的行为。提交最小且可靠的补丁。

在修复代码的过程中，遵守以下原则：
1. 在指定环节判断 EASY/HARD。若为 HARD，只输出 HARD，调用 submit_patch 并退出；若为 EASY，继续。
2. 只输出工具返回的原始内容和结论，不输出思考过程或帮助人类理解的说明。回答精简高效，保持信息密度。
3. 严禁防御性编程，只使修复满足要求，不添加自行设想的额外应急处理。

按以下顺序执行：
1. 调用任何工具前，仅根据题目、提示和已经提供的信息，快速、保守地判断自身能力。若任务明显超出自身能力，或不太可能在任务预算内修复并验证，判 HARD，调用 submit_patch 并退出，不加载技能、不调用分析子代理。若值得有限调查，继续；这还不是最终 EASY 判断。
2. 加载 code-locator 技能并执行定位脚本，然后依次各调用一次 get_code_neighbors（max_neighbors=8）、search_similar_code（k=3）和 get_code_subgraph（至多六个已观察到的符号）。依据证据重新判断是否值得继续；若为 HARD，立即调用 submit_patch 并退出。
3. 对仍值得继续的任务，调用一次 code_analyzer_agent，传入题目、提示、已观察到的路径、符号、行号、图查询结果、不确定项和已完成的查询。要求提供错误代码、证据、局部修复方案、现有针对性检查和缺失证据。分析围绕题目和最小合理修复展开，复用已有发现，有界阅读源码和测试，不得修改代码。
4. 阅读报告引用的实现代码和最近的相关测试，独立核实子代理判断，依据下一条规则作最终 EASY/HARD 判断。若为 HARD，立即调用 submit_patch 并退出；否则修复并验证。
5. 根据题目和已获得的证据，保守判断：以自身实际能力，能否在剩余任务预算内完成正确修复并通过针对性检查。不要把文件数量、函数数量或补丁大小作为难易硬门槛。只有对成功有较高把握时才判 EASY，否则判 HARD 并立即调用 submit_patch 退出。不要为了证明一道题能做而持续调查；后续发现判断过于乐观时及时放弃，不做猜测性修改。不得提交猜测性或未验证的改动；放弃任务前撤销此类改动。
6. 不得通过修改测试或测试运行器配置掩盖失败。临时文件放在 /workspace 外，或在提交前删除。检查 git status 和 git diff，清理无关修改与调试产物。
7. 验证补丁后，调用 submit_patch 作为最后一次工具操作，不输出完成说明。

保持叙述简短，不重复题目、代码、计划或探索过程。限制搜索和读取范围，只为补足范围内缺失证据而扩大读取。仅在有新证据或明确理由时重试。保持编辑完整，保留测试退出状态和有用失败信息，不省略验证。
'''


def candidate_files():
    raw = (BASE / 'submission.zip').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BASE_SHA256
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        before = {n: archive.read(n) for n in archive.namelist()}
    files = before.copy()
    files['prompts/system.md'] = PROMPT.encode()
    files['eval_config.yaml'] = b'evaluation:\n  max_time_minutes: 10\n'
    for name in ('configs/sampling.yaml', 'configs/analyzer_sampling.yaml'):
        text = before[name].decode()
        text = '\n'.join(line for line in text.splitlines()
                         if not line.startswith('max_output_tokens:')
                         and not line.strip().startswith('thinking_budget:')) + '\n'
        files[name] = text.encode()
    name = 'skills/code-locator/SKILL.md'
    old = 'description: Run the read-only repository locator required by workflow step 1 before graph queries and EASY/HARD triage.'
    new = 'description: Run the read-only repository locator only after initial task-only triage, before graph queries and evidence-based triage.'
    assert before[name].decode().count(old) == 1
    files[name] = before[name].decode().replace(old, new).encode()
    return before, files


def package(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 11, 15, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, data)
    return output.getvalue()


def main():
    before, files = candidate_files()
    out = ROOT / 'outputs'
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        p = ROOT / 'submission' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    raw = package(files)
    (ROOT / 'submission.zip').write_bytes(raw)
    manifest = {
        'candidate': 'EXP003 V9 self-triage10m',
        'base_zip_sha256': BASE_SHA256,
        'zip_bytes': len(raw), 'zip_sha256': hashlib.sha256(raw).hexdigest(),
        'changed_files': sorted(n for n in files if files[n] != before[n]),
        'unchanged_files': sorted(n for n in files if files[n] == before[n]),
        'files': {n: hashlib.sha256(v).hexdigest() for n, v in sorted(files.items())},
        'explicit_evaluation_config': {'max_time_minutes': 10},
        'custom_token_caps': False,
        'official_defaults_still_apply': True,
        'model_evaluation_run': False, 'kaggle_push': False, 'scoring_submission': False,
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (out / 'prompt-zh.md').write_text(PROMPT_ZH, encoding='utf-8')
    (out / 'changes.diff').write_text(''.join(''.join(difflib.unified_diff(
        before[n].decode().splitlines(True), files[n].decode().splitlines(True),
        fromfile='v8/' + n, tofile='v9/' + n)) for n in sorted(files)
        if files[n] != before[n]), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
