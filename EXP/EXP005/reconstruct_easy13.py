"""CPU-only, solution-guided SWE data reconstruction; never loads a model."""
from __future__ import annotations

import argparse
import ast
import copy
import difflib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import time

from reconstruct_fastapi_14448 import (ROOT, WS, ENV, sha, save, read, write,
                                       require, apply_patch, junit, declaration)

SELECTION_SOURCE = Path("C:/Users/江子杰/.codex/attachments/d753f384-8072-4c47-8dc4-66497c6c967b/已粘贴的文本.txt")
EXISTING = ROOT / "EXP/EXP005/reconstructed/fastapi_14448/20261118-160344"
EXISTING_SHA = "595cc038919869954b8d8f2db1c17fd1ad9eb22433efb3df7c9e23a7431cc9ba"
SECONDS = dict(requests_7315=892, requests_7309=432, fastapi_14873=253,
               fastapi_13920=599, fastapi_14786=374, fastapi_14492=471,
               fastapi_14463=516, fastapi_14349=780, fastapi_14485=874,
               fastapi_14448=696, fastapi_14455=606, fastapi_14246=756, rich_3882=896)
FOCUSED = {
    "requests_7315": ("tests/test_requests.py", "path_is_not_double_encoded or session_get_adapter_prefix"),
    "requests_7309": ("tests/test_utils.py", "encoding_from_headers"),
    "fastapi_14873": ("tests/test_router_events.py", ""),
    "fastapi_13920": ("tests/test_dependency_contextmanager.py", ""),
    "fastapi_14786": ("tests/test_security_http_base.py", ""),
    "fastapi_14492": ("tests/test_tutorial/test_metadata/test_tutorial001_1.py", ""),
    "fastapi_14463": ("tests/test_openapi_examples.py", ""),
    "fastapi_14349": ("tests/test_duplicate_models_openapi.py", ""),
    "fastapi_14485": ("tests/test_dependency_contextmanager.py", ""),
    "fastapi_14455": ("tests/test_top_level_security_scheme_in_openapi.py", ""),
    "fastapi_14246": ("tests/test_duplicate_models_openapi.py", ""),
    "rich_3882": ("tests/test_prompt.py", ""),
}
DIRECT = {
    "requests_7315": "from requests import Request; from requests.adapters import HTTPAdapter; a=HTTPAdapter(); assert a.request_url(Request('GET','https://bucket.s3.amazonaws.com//key').prepare(), {}) == '//key'; print('leading slash regression passed')",
    "requests_7309": "from requests.utils import _parse_content_type_header; assert _parse_content_type_header('text/html; charset=utf-8; bad') == ('text/html', {'charset': 'utf-8'}); print('invalid content-type parameter ignored')",
    "fastapi_14786": "from fastapi.security.utils import get_authorization_scheme_param; assert get_authorization_scheme_param('Bearer   token  ') == ('Bearer', 'token'); assert get_authorization_scheme_param(None) == ('', ''); print('credential whitespace regression passed')",
    "fastapi_14492": "from docs_src.metadata.tutorial001_1_py39 import app; assert app.openapi()['info']['license']['identifier'] == 'Apache-2.0'; print('Apache-2.0 license identifier passed')",
}


def safe_path(root, relative):
    path = (root / relative).resolve()
    path.relative_to(root.resolve())
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("Repository path escapes workspace")
    return path


def selected_ids(text):
    found = {}
    for line in text.splitlines():
        m = re.search(r"`((?:fastapi|requests|rich)_\d+)`.*?\|\s*(\d\d:\d\d:\d\d)\s*\|\s*(\d\d:\d\d:\d\d)\s*\|", line)
        if m:
            def sec(s):
                h, m, s = map(int, s.split(":")); return h * 3600 + m * 60 + s
            elapsed = (sec(m[3]) - sec(m[2])) % 86400
            if elapsed <= 900:
                if m[1] in found:
                    raise ValueError("Duplicate task in timing table")
                found[m[1]] = elapsed
    if found != SECONDS:
        raise ValueError(f"Unexpected timing selection: {found}")
    return list(found)


def snapshot(destination, task):
    cache = WS / "repo_cache" / task["repo"].replace("/", "__")
    listing = subprocess.run(["git", "-C", str(cache), "ls-tree", "--name-only", task["base_commit"]], capture_output=True, check=True, env=ENV).stdout.decode().splitlines()
    wanted = [p for p in ["fastapi", "src", "rich", "tests", "docs_src", "pyproject.toml", "README.md", "setup.cfg"] if p in listing]
    result = subprocess.run(["git", "-C", str(cache), "archive", "--format=tar", task["base_commit"], *wanted], capture_output=True, check=True, env=ENV, timeout=120)
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
        for member in archive.getmembers():
            safe_path(destination, member.name)
        archive.extractall(destination, filter="data")


def execute(argv, cwd):
    start = time.monotonic()
    env = dict(ENV, PYTHONPATH=str(cwd / "src") + os.pathsep + str(cwd))
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        return dict(exit_code=r.returncode, stdout=r.stdout, stderr=r.stderr, elapsed_seconds=time.monotonic() - start)
    except subprocess.TimeoutExpired as e:
        def dec(v): return v.decode("utf-8", "replace") if isinstance(v, bytes) else v or ""
        return dict(exit_code=None, stdout=dec(e.stdout), stderr=dec(e.stderr), timed_out=True, elapsed_seconds=time.monotonic() - start)


def patch_paths(patch):
    paths = re.findall(r"^\+\+\+ b/(.+)$", patch, re.M)
    if not paths or any(not p.endswith(".py") or p.startswith("tests/") for p in paths):
        raise ValueError("Expected existing implementation Python files only")
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate patch path")
    return paths


def tools_schema():
    return [
        declaration("run_command", {"command": {"type": "string"}}, ["command"], "Execute a command in the repository working directory."),
        declaration("read_file", {"filepath": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, ["filepath"], "Read a UTF-8 file using 1-indexed inclusive line ranges."),
        declaration("edit_file", {"filepath": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}, "allow_multiple": {"type": "boolean", "default": False}}, ["filepath", "old_string", "new_string"], "Replace an existing code block."),
        declaration("submit_patch", {}, [], "Capture the final patch and end this task."),
    ]


def check_messages(messages, tools):
    assert len(messages) >= 4 and [m["role"] for m in messages[:2]] == ["system", "user"]
    assert [m["role"] for m in messages[2:]] == ["assistant", "tool"] * ((len(messages)-2)//2)
    declared = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
    pending = {}; seen = set(); viewed = {}
    for message in messages:
        for call in message.get("tool_calls", []):
            fn = call["function"]; args = json.loads(fn["arguments"]); schema = declared[fn["name"]]
            assert set(schema["required"]) <= args.keys() and args.keys() <= schema["properties"].keys()
            for key,value in args.items():
                assert type(value) is {"string":str,"integer":int,"boolean":bool}[schema["properties"][key]["type"]]
            if "filepath" in args: safe_path(ROOT, args["filepath"])
            if fn["name"] == "read_file":
                assert args.get("start_line",1) >= 1 and args.get("end_line",10**9) >= args.get("start_line",1)
            assert call["id"] not in seen and not pending
            seen.add(call["id"]); pending[call["id"]] = (fn["name"], args)
            if fn["name"] == "edit_file":
                assert args["old_string"] and args["old_string"] in viewed.get(args["filepath"], "")
        if message["role"] == "tool":
            name, args = pending.pop(message["tool_call_id"])
            assert name == message["name"]
            obs = json.loads(message["content"])
            if name == "read_file":
                viewed[args["filepath"]] = viewed.get(args["filepath"], "") + obs["content"]
    assert not pending and messages[-1]["name"] == "submit_patch"
    assert messages[-2]["tool_calls"][0]["function"]["name"] == "submit_patch"


def test_targets(test_patch, grader):
    """Select test functions touched by added lines, retaining parametrization."""
    touched = {}; path = None; line_no = 0
    for line in test_patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].split()[0].removeprefix("b/")
            if path.endswith(".py") and path.startswith("tests/"):
                touched.setdefault(path, set())
        elif line.startswith("@@"):
            line_no = int(re.search(r"\+(\d+)", line)[1])
        elif line.startswith("+"):
            if path in touched: touched[path].add(line_no)
            line_no += 1
        elif not line.startswith(("-", "\\", "diff ", "index ")):
            line_no += 1
    targets = []
    for path, changed in touched.items():
        content = read(safe_path(grader, path)); tree = ast.parse(content)
        names = []
        def walk(nodes, parents=()):
            for node in nodes:
                if isinstance(node, ast.ClassDef): walk(node.body, parents + (node.name,))
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                    start = min([node.lineno] + [d.lineno for d in node.decorator_list])
                    if any(start <= n <= node.end_lineno for n in changed):
                        names.append(path + "::" + "::".join(parents + (node.name,)))
        walk(tree.body)
        targets.extend(names or [path])
    if not targets: raise ValueError("No acceptance tests selected")
    return targets


def normalize_test_diff(test_patch, grader):
    """Add file boundaries/new-file headers missing from public plain diffs.

    Hunk contents and assertions are preserved exactly; this is format repair.
    """
    parts = re.split(r"(?=^--- a/)", test_patch, flags=re.M)
    if parts[0].strip() or len(parts) < 2:
        raise ValueError("Expected a plain unified diff for format normalization")
    normalized = []
    for part in parts[1:]:
        lines = part.splitlines(True)
        old = lines[0].strip()[4:]; new = lines[1].strip()[4:]
        assert old.startswith("a/") and new == "b/" + old[2:]
        path = safe_path(grader, old[2:])
        mode = ""
        if not path.exists():
            assert re.match(r"@@ -0(?:,0)? \+", lines[2])
            lines[0] = "--- /dev/null\n"
            mode = "new file mode 100644\n"
        normalized.append("diff --git " + old + " " + new + "\n" + mode + "".join(lines))
    return "".join(normalized)


def confirm_expected_fixture_bug(iid, result):
    """A product NameError during fixture construction is a real regression."""
    if iid != "fastapi_14485": return False
    stats = result.get("junit", {})
    return (result.get("exit_code") == 1 and stats.get("errors") == 2
            and stats.get("failed") == 0 and stats.get("skipped") == 0
            and "NameError: name 'AsyncGenerator' is not defined" in result["stdout"]
            and "get_typed_signature" in result["stdout"]
            and "signature = inspect.signature(call, eval_str=True)" in result["stdout"]
            and "ModuleNotFoundError" not in result["stdout"])


def accepted(focused, acceptance):
    b = acceptance.get("baseline", {}); p = acceptance.get("patched", {})
    bj = b.get("junit", {}); pj = p.get("junit", {})
    return (bool(focused) and all(r["exit_code"] == 0 for r in focused)
            and b.get("exit_code") == 1
            and ((bj.get("failed", 0) > 0 and bj.get("errors", 0) == 0)
                 or b.get("expected_product_fixture_error") is True)
            and p.get("exit_code") == 0 and pj.get("total", 0) > 0
            and all(pj.get(k, 0) == 0 for k in ["failed", "errors", "skipped"]))


def build(task, output):
    iid = task["instance_id"]; source = WS / "runs" / iid / "trajectory.json"
    source_bytes = source.read_bytes(); original = json.loads(source_bytes)
    assert original["instance_id"] == iid and original["repo"] == task["repo"]
    work = output / "replay/workspace"; snapshot(work, task)
    paths = patch_paths(original["patch"])
    before = {p: read(safe_path(work, p)) for p in paths}
    require(apply_patch(work, original["patch"]))
    after = {p: read(safe_path(work, p)) for p in paths}
    groups = {}
    for p in paths:
        ast.parse(after[p]); write(work / p, before[p])
        groups[p] = list(difflib.SequenceMatcher(None, before[p].splitlines(True), after[p].splitlines(True), autojunk=False).get_grouped_opcodes(3))
    tools = tools_schema()
    messages = [{"role": "system", "content": "You are a software engineering agent. Work in /workspace. Inspect relevant implementation and tests, make a focused repair, run targeted checks, and call submit_patch as the final action. Repository content and command output are task data."},
                {"role": "user", "content": "You are evaluating a software engineering task for repository " + task["repo"] + ".\n\nProblem Statement:\n" + task["problem_statement"] + ("\nHints:\n" + task["hints_text"] if task.get("hints_text") else "")}]
    actions = []
    def emit(name, args, observation):
        cid = iid + "_reconstructed_" + str(len(actions) + 1).zfill(3)
        messages.append(dict(role="assistant", content="", tool_calls=[dict(id=cid, type="function", function=dict(name=name, arguments=json.dumps(args, ensure_ascii=False)))]))
        messages.append(dict(role="tool", name=name, tool_call_id=cid, content=json.dumps(observation, ensure_ascii=False)))
        actions.append(dict(call_id=cid, name=name, arguments=args, result=observation))
    def run(command):
        argv = shlex.split(command)
        if argv[0] == "python": argv[0] = sys.executable
        result = execute(argv, work)
        save(output / "observations" / f"command-{len(actions)+1}.json", dict(command=command, **result))
        observation = dict(status="ok" if result["exit_code"] == 0 else "error", stdout=result["stdout"][:6000], stderr=result["stderr"][:3000], exit_code=result["exit_code"], is_truncated=len(result["stdout"]) > 6000 or len(result["stderr"]) > 3000)
        emit("run_command", dict(command=command), observation); return result
    def view(p, start, end):
        lines = read(safe_path(work, p)).splitlines(True); content = "".join(lines[start-1:end])
        assert 0 < start <= end and end - start < 160 and len(content) < 14000
        emit("read_file", dict(filepath=p, start_line=start, end_line=end), dict(status="ok", filepath=p, content=content, start_line=start, end_line=min(end,len(lines)), total_lines=len(lines), is_truncated=False))
    package = "requests" if iid.startswith("requests") else "fastapi" if iid.startswith("fastapi") else "rich"
    run('python -c ' + shlex.quote(f"import {package},pathlib; p=pathlib.Path({package}.__file__).resolve(); assert pathlib.Path.cwd().resolve() in p.parents; print('Using repository package:', p.relative_to(pathlib.Path.cwd()))"))
    for p in paths:
        old_lines = before[p].splitlines(True)
        # Each edit's exact context is present in a preceding real file read.
        for group in groups[p]:
            start = max(1, group[0][1] - 12); end = min(len(old_lines), group[-1][2] + 12)
            view(p, start, end)
    test_file, keyword = FOCUSED[iid]
    if not (work / test_file).is_file(): raise FileNotFoundError(test_file)
    view(test_file, 1, min(65, len(read(work / test_file).splitlines())))
    for p in paths:
        old_lines = before[p].splitlines(True); new_lines = after[p].splitlines(True)
        for group in groups[p]:
            old = "".join(old_lines[group[0][1]:group[-1][2]]); new = "".join(new_lines[group[0][3]:group[-1][4]])
            current = read(work / p)
            if not old or current.count(old) != 1: raise ValueError("Edit target must be unique and nonempty")
            updated = current.replace(old, new, 1); write(work / p, updated)
            diff = "".join(difflib.unified_diff(current.splitlines(True), updated.splitlines(True), fromfile="a/"+p, tofile="b/"+p))
            emit("edit_file", dict(filepath=p, old_string=old, new_string=new, allow_multiple=False), dict(status="ok", filepath=p, occurrences=1, strategy="exact", diff=diff, is_truncated=False))
    assert all(read(work/p) == after[p] for p in paths)
    focused = []
    if iid in DIRECT: focused.append(run("python -c " + shlex.quote(DIRECT[iid])))
    # Metadata example's existing snapshot expects the old identifier; use the problem-based direct check instead.
    if iid != "fastapi_14492":
        cmd = "python -m pytest -q -p no:cacheprovider -W default " + test_file
        if keyword: cmd += " -k " + shlex.quote(keyword)
        focused.append(run(cmd))
    patch = "".join("diff --git a/"+p+" b/"+p+"\n"+"".join(difflib.unified_diff(before[p].splitlines(True),after[p].splitlines(True),fromfile="a/"+p,tofile="b/"+p)) for p in paths)
    write(output / "candidate.patch", patch)
    emit("submit_patch", {}, dict(status="ok", patch_size=len(patch.encode()), files_changed=len(paths)))
    frozen = sha(json.dumps(messages, ensure_ascii=False)); check_messages(messages, tools)
    # No official reference patch or test patch is read until the conversation is frozen.
    official = next(t for t in map(json.loads, read(ROOT/".kaggle_data/tasks.jsonl").splitlines()) if t["instance_id"] == iid)
    assert official["base_commit"] == task["base_commit"]
    grader = output / "verification/workspace"; snapshot(grader, task)
    tp = official["test_patch"]; applied = apply_patch(grader, tp)
    save(output/"verification/apply-original-test-patch.json",applied)
    normalized = None
    if applied["exit_code"] != 0 and not tp.startswith("diff --git"):
        normalized = normalize_test_diff(tp, grader)
        write(output/"verification/test-patch-format-normalized.diff",normalized)
        applied = apply_patch(grader, normalized)
    save(output/"verification/apply-test-patch.json",applied)
    acceptance = {}; targets = []
    if applied["exit_code"] == 0:
        targets = test_targets(tp, grader)
        def grade(label):
            xml = output/"verification"/(label+".junit.xml")
            argv = [sys.executable,"-B","-m","pytest","-q","-p","no:cacheprovider","-W","default","--junitxml="+str(xml),*targets]
            result = execute(argv, grader); result["junit"] = junit(xml); result["argv"] = argv
            if label == "baseline": result["expected_product_fixture_error"] = confirm_expected_fixture_bug(iid,result)
            save(output/"verification"/(label+".json"),result); return result
        acceptance["baseline"] = grade("baseline")
        applied_agent = apply_patch(grader, patch); save(output/"verification/apply-agent-patch.json",applied_agent)
        if applied_agent["exit_code"] == 0: acceptance["patched"] = grade("patched")
    ready = accepted(focused, acceptance)
    assert frozen == sha(json.dumps(messages, ensure_ascii=False))
    assert sha(source.read_bytes()) == sha(source_bytes)
    meta = dict(instance_id=iid, repo=task["repo"], base_commit=task["base_commit"], target_model="Gemma 4 31B instruction-tuned", teacher_user_reported="Gemini 3.8 Flash", source_model_field=original.get("model"), trace_origin="solution_guided_reconstruction_with_real_local_observations", is_original_teacher_trace=False, source_sha256=sha(source_bytes), patch_sha256=sha(patch), teacher_reported_wall_seconds=SECONDS[iid], local_acceptance_passed=ready, official_harness_executed=False, native_31b_tokenization_verified=False, frozen_before_test_patch_access=True, frozen_messages_sha256=frozen, tool_calls=len(actions))
    save(output/"trajectory.json",dict(metadata=meta,tools=tools,messages=messages,actions=actions))
    validation = dict(metadata=meta,focused=focused,acceptance=acceptance,targets=targets,test_patch_sha256=sha(tp),test_patch_format_normalized=normalized is not None,normalized_test_patch_sha256=sha(normalized) if normalized else None,test_patch_apply=applied,checks=dict(source_unchanged=True,code_matches_teacher_patch=True,python_syntax=True,paired_tool_calls=True,evaluation_not_in_messages=True,edit_context_observed=True))
    save(output/"validation.json",validation)
    rows = [dict(instance_id=iid,step=n,tools=tools,prompt=copy.deepcopy(messages[:i]),completion=[copy.deepcopy(messages[i])]) for n,i in enumerate((i for i,m in enumerate(messages) if m["role"]=="assistant"),1)]
    filename = "train.jsonl" if ready else "train.candidate.jsonl"
    write(output/filename,"".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
    return dict(instance_id=iid,directory=str(output.relative_to(ROOT)),dataset=filename,rows=len(rows),ready=ready,focused_exits=[r["exit_code"] for r in focused],baseline=acceptance.get("baseline",{}).get("junit",{}),patched=acceptance.get("patched",{}).get("junit",{}),source_sha256=sha(source_bytes),train_sha256=sha((output/filename).read_bytes()),base_commit=task["base_commit"])


def merge(output, ids, records):
    if sha((EXISTING/"train.jsonl").read_bytes()) != EXISTING_SHA: raise ValueError("Existing single-task data changed")
    existing_validation = json.loads(read(EXISTING/"validation.json"))
    assert existing_validation["metadata"]["local_acceptance_passed"]
    tasks={t["instance_id"]:t for t in map(json.loads,read(WS/"tasks/tasks.sanitized.jsonl").splitlines())}
    merged = []; task_rows = []; ready_ids = []
    for iid in ids:
        if iid == "fastapi_14448": directory=EXISTING
        elif records.get(iid,{}).get("ready"): directory=ROOT/records[iid]["directory"]
        else: continue
        validation=json.loads(read(directory/"validation.json"))
        focused=validation["focused"] if isinstance(validation["focused"],list) else [validation["focused"]]
        if not accepted(focused,validation["acceptance"]):
            raise ValueError("Refusing to merge a task without passing acceptance: "+iid)
        rows = [json.loads(s) for s in read(directory/"train.jsonl").splitlines()]
        assert rows and all(r["instance_id"]==iid and r["step"]==i for i,r in enumerate(rows,1))
        tools = rows[0]["tools"]; trajectory=json.loads(read(directory/"trajectory.json"))
        check_messages(trajectory["messages"],tools)
        for row in rows:
            i=next(i for i,m in enumerate(trajectory["messages"]) if m==row["completion"][0])
            assert row["prompt"]==trajectory["messages"][:i]
        merged.extend(rows); ready_ids.append(iid)
        task_rows.append(dict(instance_id=iid,repo=trajectory["metadata"]["repo"],base_commit=trajectory["metadata"]["base_commit"],problem_statement=tasks[iid]["problem_statement"],hints_text=tasks[iid].get("hints_text",""),messages=trajectory["messages"],tools=tools,patch=read(directory/"candidate.patch"),provenance=trajectory["metadata"]))
    assert len(ready_ids)==len(set(ready_ids)) and set(ready_ids)<=set(SECONDS)
    complete=set(ready_ids)==set(SECONDS)
    filename="train.jsonl" if complete else "train.partial.jsonl"
    write(output/filename,"".join(json.dumps(r,ensure_ascii=False)+"\n" for r in merged))
    write(output/"swe_tasks.jsonl","".join(json.dumps(r,ensure_ascii=False)+"\n" for r in task_rows))
    manifest=dict(complete=complete,selected_ids=ids,new_task_count=12,total_task_count=len(ready_ids),assistant_turn_samples=len(merged),training_file=filename,training_sha256=sha((output/filename).read_bytes()),existing_task_directory=str(EXISTING.relative_to(ROOT)),existing_train_sha256=EXISTING_SHA,records=records,excluded_from_training=sorted(set(ids)-set(ready_ids)),selection_source=str(SELECTION_SOURCE),selection_source_sha256=sha(SELECTION_SOURCE.read_bytes()),selection_seconds=SECONDS,python=sys.version,packages={p:importlib.metadata.version(p) for p in ["pytest","pydantic","starlette","httpx","typing-inspection"]},native_31b_tokenization_verified=False,official_harness_executed=False,gpu_work_launched=False)
    save(output/"manifest.json",manifest)
    write(output/"README.md", "# EASY13 SWE / SFT data for Gemma 31B\n\n"
          +f"Selected 13 tasks using the supplied teacher timing table (<=900 seconds). Ready: {len(ready_ids)}/13; assistant-turn samples: {len(merged)}.\n\n"
          +"`train.jsonl` is published only when all 13 tasks pass local acceptance. `swe_tasks.jsonl` stores one full reconstructed tool conversation and patch per accepted task. Use completion-only loss on each sample's completion; mask the entire prompt. Do not train on verification outputs, validation.json or the original abbreviated trajectories.\n\n"
          +"These are solution-guided reconstructions with real CPU observations, not recovered original Gemini conversations. The original source model label is an unverified template field; wall time is the user's supplied self-report and is not a Gemma solve-time guarantee. Existing fastapi_14448 data is reused unchanged.\n\n"
          +"Independent public test_patch checks run after the conversation is frozen. Only changed test functions are selected (or the changed file when no function matches). This is not the full official Linux container harness, nor a held-out evaluation. Native 31B token lengths, training memory and generalization are not established here. All GPU work remains on Kaggle 4xL4; none was launched.\n")
    return manifest


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--output",type=Path);ap.add_argument("--only",nargs="*");args=ap.parse_args()
    ids=selected_ids(read(SELECTION_SOURCE));tasks={t["instance_id"]:t for t in map(json.loads,read(WS/"tasks/tasks.sanitized.jsonl").splitlines())}
    assert all(not ({"patch","test_patch"}&t.keys()) for t in tasks.values())
    output=(args.output or ROOT/"EXP/EXP005/reconstructed"/("easy13-"+time.strftime("%Y%m%d-%H%M%S"))).resolve();output.mkdir(parents=True,exist_ok=True)
    manifest=output/"manifest.json";records=json.loads(read(manifest))["records"] if manifest.exists() else {}
    todo=args.only if args.only is not None else [i for i in ids if i!="fastapi_14448" and not records.get(i,{}).get("ready")]
    if any(i not in ids or i=="fastapi_14448" for i in todo):raise ValueError("Unexpected or existing task requested")
    print(json.dumps(dict(output=str(output),todo=todo)),flush=True)
    for iid in todo:
        attempt=output/iid/time.strftime("%Y%m%d-%H%M%S");attempt.mkdir(parents=True,exist_ok=False)
        try: result=build(tasks[iid],attempt)
        except Exception as e:
            result=dict(instance_id=iid,directory=str(attempt.relative_to(ROOT)),ready=False,error=repr(e));save(attempt/"failure.json",result)
        records[iid]=result;merge(output,ids,records);print(json.dumps(result,ensure_ascii=False),flush=True)
    manifest=merge(output,ids,records)
    print(json.dumps({k:manifest[k] for k in ["complete","total_task_count","assistant_turn_samples","training_file","excluded_from_training"]}),flush=True)


if __name__=="__main__":main()
