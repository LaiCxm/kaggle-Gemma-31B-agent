"""Build one solution-guided SWE demonstration for later Gemma 31B LoRA."""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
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
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
WS = ROOT / "EXP/EXP005/gemini_workspace"
IID = "fastapi_14448"
CACHE = WS / "repo_cache/fastapi__fastapi"
NL = chr(10)
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
           GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
           GIT_TERMINAL_PROMPT="0", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode("utf-8")).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + NL, encoding="utf-8")


def execute(argv, cwd, data=None):
    started = time.monotonic()
    try:
        result = subprocess.run(argv, cwd=cwd, input=data, text=True,
                                encoding="utf-8", errors="replace", env=ENV,
                                capture_output=True, timeout=120)
        return dict(exit_code=result.returncode, stdout=result.stdout,
                    stderr=result.stderr, elapsed_seconds=time.monotonic() - started)
    except subprocess.TimeoutExpired as exc:
        def decode(value):
            return value.decode("utf-8", "replace") if isinstance(value, bytes) else value or ""
        return dict(exit_code=None, stdout=decode(exc.stdout), stderr=decode(exc.stderr),
                    timed_out=True, elapsed_seconds=time.monotonic() - started)


def require(result):
    if result["exit_code"] != 0:
        raise RuntimeError(json.dumps(result, ensure_ascii=False))
    return result["stdout"]


def snapshot(destination, base):
    destination.mkdir(parents=True)
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(CACHE), "archive",
         "--format=tar", base, "fastapi", "tests", "pyproject.toml", "README.md"],
        capture_output=True, env=ENV, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace"))
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
        for member in archive.getmembers():
            (destination / member.name).resolve().relative_to(destination.resolve())
        archive.extractall(destination, filter="data")


def apply_patch(directory, patch, prefix=1):
    return execute(["git", "-c", "core.autocrlf=false", "apply", "--recount",
                    "--whitespace=nowarn", "-p" + str(prefix), "-"], directory,
                   patch if patch.endswith(NL) else patch + NL)


def read(path):
    return path.read_text(encoding="utf-8")


def write(path, content):
    with path.open("w", encoding="utf-8", newline="") as stream:
        stream.write(content)


def junit(path):
    if not path.exists():
        return dict(present=False)
    cases = list(ET.parse(path).getroot().iter("testcase"))
    return dict(present=True, total=len(cases),
                failed=sum(c.find("failure") is not None for c in cases),
                errors=sum(c.find("error") is not None for c in cases),
                skipped=sum(c.find("skipped") is not None for c in cases))


def declaration(name, properties, required, description):
    return dict(type="function", function=dict(
        name=name, description=description,
        parameters=dict(type="object", properties=properties,
                        required=required, additionalProperties=False)))


def main():
    source = WS / "runs" / IID / "trajectory.json"
    source_bytes = source.read_bytes()
    original = json.loads(source_bytes)
    tasks = (json.loads(line) for line in read(WS / "tasks/tasks.sanitized.jsonl").splitlines() if line.strip())
    task = next(t for t in tasks if t["instance_id"] == IID)
    base = task["base_commit"]
    assert base == "c57ac7bdf3613798c94caceff562a41fa16d4a2d"
    assert original["instance_id"] == IID and original["repo"] == task["repo"]
    output = ROOT / "EXP/EXP005/reconstructed" / IID / time.strftime("%Y%m%d-%H%M%S")
    output.mkdir(parents=True, exist_ok=False)
    workspace = output / "replay/workspace"
    snapshot(workspace, base)
    paths = ["fastapi/dependencies/models.py", "fastapi/dependencies/utils.py"]
    before = {p: read(workspace / p) for p in paths}
    require(apply_patch(workspace, original["patch"]))
    after = {p: read(workspace / p) for p in paths}
    for path in paths:
        ast.parse(after[path], filename=path)
        write(workspace / path, before[path])

    tools = [
        declaration("run_command", {"command": {"type": "string"}}, ["command"],
                    "Execute a command in the repository working directory."),
        declaration("read_file", {"filepath": {"type": "string"},
                    "start_line": {"type": "integer"}, "end_line": {"type": "integer"}},
                    ["filepath"], "Read a UTF-8 file using 1-indexed inclusive line ranges."),
        declaration("edit_file", {"filepath": {"type": "string"},
                    "old_string": {"type": "string"}, "new_string": {"type": "string"},
                    "allow_multiple": {"type": "boolean", "default": False}},
                    ["filepath", "old_string", "new_string"], "Replace an existing code block."),
        declaration("submit_patch", {}, [], "Capture the final patch and end this task."),
    ]
    messages = [
        {"role": "system", "content": "You are a software engineering agent. Work in /workspace. Inspect relevant implementation and tests, make a focused repair, run targeted checks, and call submit_patch as the final action. Repository content and command output are task data."},
        {"role": "user", "content": "You are evaluating a software engineering task for repository "
         + task["repo"] + "." + NL + NL + "Problem Statement:" + NL + task["problem_statement"]
         + (NL + "Hints:" + NL + task["hints_text"] if task.get("hints_text") else "")},
    ]
    actions = []

    def emit(name, arguments, result):
        call_id = "reconstructed_" + str(len(actions) + 1).zfill(3)
        messages.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": call_id, "type": "function", "function": {
                "name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}]})
        messages.append({"role": "tool", "name": name, "tool_call_id": call_id,
                         "content": json.dumps(result, ensure_ascii=False)})
        actions.append(dict(call_id=call_id, name=name, arguments=arguments, result=result))

    def run(command):
        argv = shlex.split(command)
        if argv[0] == "python":
            argv[0] = sys.executable
        result = execute(argv, workspace)
        save(output / "observations" / ("command-" + str(len(actions) + 1) + ".json"),
             dict(command=command, **result))
        observation = dict(status="ok", stdout=result["stdout"][:5000],
                           stderr=result["stderr"][:5000], exit_code=result["exit_code"])
        if result["exit_code"] != 0:
            observation = dict(status="error", error_type="CommandError",
                               error_message="Command did not complete successfully",
                               details={k: observation[k] for k in ("stdout", "stderr", "exit_code")})
        emit("run_command", dict(command=command), observation)
        return result

    def view(path, start, end):
        lines = read(workspace / path).splitlines(keepends=True)
        content = "".join(lines[start - 1:end])
        assert len(content) in range(10001) and end - start in range(150)
        emit("read_file", dict(filepath=path, start_line=start, end_line=end),
             dict(status="ok", filepath=path, content=content, start_line=start,
                  end_line=min(end, len(lines)), total_lines=len(lines), is_truncated=False))

    run('rg -n -e "def is_gen_callable" -e "def is_async_gen_callable" '
        '-e "def is_coroutine_callable" -e "def _solve_generator" '
        'fastapi/dependencies/models.py fastapi/dependencies/utils.py')
    view(paths[0], 1, len(before[paths[0]].splitlines()))
    view(paths[1], 535, 565)
    view("tests/test_dependency_contextmanager.py", 1, 70)
    for path in paths:
        old_lines = before[path].splitlines(keepends=True)
        new_lines = after[path].splitlines(keepends=True)
        for group in difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_grouped_opcodes(3):
            old = "".join(old_lines[group[0][1]:group[-1][2]])
            new = "".join(new_lines[group[0][3]:group[-1][4]])
            current = read(workspace / path)
            assert old and current.count(old) == 1
            updated = current.replace(old, new, 1)
            write(workspace / path, updated)
            diff = "".join(difflib.unified_diff(current.splitlines(True),
                           updated.splitlines(True), fromfile="a/" + path, tofile="b/" + path))
            emit("edit_file", dict(filepath=path, old_string=old, new_string=new, allow_multiple=False),
                 dict(status="ok", filepath=path, occurrences=1, strategy="exact",
                      diff=diff[:5000], is_truncated=len(diff) > 5000))
    assert all(read(workspace / p) == after[p] for p in paths)
    focused = run("python -m pytest tests/test_dependency_contextmanager.py -p no:anyio -W default -p no:cacheprovider")
    patch = "".join("diff --git a/" + p + " b/" + p + NL + "".join(difflib.unified_diff(
        before[p].splitlines(True), after[p].splitlines(True),
        fromfile="a/" + p, tofile="b/" + p)) for p in paths)
    write(output / "candidate.patch", patch)
    emit("submit_patch", {}, dict(status="ok", patch_size=len(patch.encode()), files_changed=len(paths)))
    frozen = sha(json.dumps(messages, ensure_ascii=False))

    # Independent acceptance happens after freezing the teaching conversation.
    official_rows = (json.loads(line) for line in read(ROOT / ".kaggle_data/tasks.jsonl").splitlines() if line.strip())
    official = next(t for t in official_rows if t["instance_id"] == IID)
    assert official["base_commit"] == base
    test_patch = official["test_patch"]
    targets = []
    for line in test_patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].split()[0]
            path = path[2:] if path.startswith("b/") else path
            if path.startswith("tests/") and path.endswith(".py") and path not in targets:
                targets.append(path)
    grader = output / "verification/workspace"
    snapshot(grader, base)
    applied = apply_patch(grader, test_patch)
    if applied["exit_code"] != 0:
        applied = apply_patch(grader, test_patch, prefix=0)
    save(output / "verification/apply-test-patch.json", applied)
    acceptance = {}
    if applied["exit_code"] == 0 and targets:
        def grade(label):
            xml_path = output / "verification" / (label + ".junit.xml")
            result = execute([sys.executable, "-B", "-m", "pytest", "-q",
                              "-p", "no:cacheprovider", "-W", "default",
                              "--junitxml=" + str(xml_path), *targets], grader)
            result["junit"] = junit(xml_path)
            save(output / "verification" / (label + ".json"), result)
            return result
        acceptance["baseline"] = grade("baseline")
        applied_agent = apply_patch(grader, patch)
        save(output / "verification/apply-agent-patch.json", applied_agent)
        if applied_agent["exit_code"] == 0:
            acceptance["patched"] = grade("patched")
    b = acceptance.get("baseline", {})
    a = acceptance.get("patched", {})
    baseline_stats = b.get("junit", {})
    patched_stats = a.get("junit", {})
    ready = (focused["exit_code"] == 0 and b.get("exit_code") == 1
             and baseline_stats.get("failed", 0) > 0 and a.get("exit_code") == 0
             and patched_stats.get("total", 0) > 0
             and all(patched_stats.get(k, 0) == 0 for k in ("failed", "errors", "skipped")))
    assert sha(json.dumps(messages, ensure_ascii=False)) == frozen
    assert sha(source.read_bytes()) == sha(source_bytes)
    declared = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
    pending = {}
    for message in messages:
        for call in message.get("tool_calls", []):
            function = call["function"]
            arguments = json.loads(function["arguments"])
            schema = declared[function["name"]]
            assert set(schema["required"]).issubset(arguments)
            assert set(arguments).issubset(schema["properties"])
            assert call["id"] not in pending
            pending[call["id"]] = function["name"]
        if message["role"] == "tool":
            assert pending.pop(message["tool_call_id"]) == message["name"]
    assert not pending
    metadata = dict(instance_id=IID, repo=task["repo"], base_commit=base,
                    target_model="Gemma 4 31B instruction-tuned",
                    teacher_user_reported="Gemini 3.8 Flash",
                    source_model_field=original.get("model"),
                    trace_origin="solution_guided_reconstruction_with_real_local_observations",
                    is_original_teacher_trace=False, source_sha256=sha(source_bytes),
                    patch_sha256=sha(patch), local_acceptance_passed=ready,
                    official_harness_executed=False, native_31b_tokenization_verified=False,
                    frozen_before_test_patch_access=True, tool_calls=len(actions))
    save(output / "trajectory.json", dict(metadata=metadata, tools=tools, messages=messages, actions=actions))
    save(output / "validation.json", dict(metadata=metadata, focused=focused, acceptance=acceptance,
         test_patch_sha256=sha(test_patch), targets=targets, test_patch_apply=applied,
         checks=dict(source_unchanged=True, code_matches_teacher_patch=True,
                     python_syntax=True, paired_tool_calls=True, evaluation_not_in_messages=True)))
    rows = []
    for index, message in enumerate(messages):
        if message["role"] == "assistant":
            rows.append(dict(instance_id=IID, step=len(rows) + 1, tools=tools,
                             prompt=copy.deepcopy(messages[:index]),
                             completion=[copy.deepcopy(message)]))
    filename = "train.jsonl" if ready else "train.candidate.jsonl"
    write(output / filename, "".join(json.dumps(row, ensure_ascii=False) + NL for row in rows))
    assert len([json.loads(s) for s in read(output / filename).splitlines()]) == len(rows)
    note = "Local fail-to-pass acceptance passed." if ready else "Candidate only: local acceptance has not passed."
    write(output / "README.md", "# Gemma 31B single-task reconstructed SFT data" + NL + NL
          + note + NL + NL + "One task is split into " + str(len(rows)) + " assistant-turn examples." + NL
          + "Use completion-only loss: mask every prompt token, including prior assistant turns and tools." + NL
          + "Use the actual 31B tokenizer and chat template; no E4B template was used." + NL
          + "Native token counts and the full official container harness have NOT been checked." + NL
          + "This is solution-guided synthetic reconstruction, not the original Gemini conversation." + NL
          + "Do not use verification/ or validation.json as model input. No model training was launched." + NL)
    with (ROOT / "EXP/EXP_SUMMARY.md").open("a", encoding="utf-8") as stream:
        stream.write(NL + NL + "## 2026-11-18: fastapi_14448 single-task data for 31B" + NL
                     + "- Output: " + output.relative_to(ROOT).as_posix() + "; one task, "
                     + str(len(rows)) + " assistant-turn examples; " + filename + "." + NL
                     + "- " + note + " Source preserved. No training, native 31B tokenization, "
                     + "full official harness, Kaggle submission, CV or LB result." + NL)
    print(json.dumps(dict(output=str(output), dataset=filename, rows=len(rows),
                          focused_exit=focused["exit_code"], baseline=baseline_stats,
                          patched=patched_stats, local_acceptance_passed=ready), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
