from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any


DEFAULT_BASE_URL = "https://api.schyler.top/v1"
DEFAULT_MODEL = "gpt-6.1-terra"
PRIVATE_CREDENTIAL_DATASET = "exp009-terra-credentials"
API_KEY_SOURCE = "none"
COMPETITION_SLUG = "gemma-4-developer-agent"
EASY_TASK_IDS = (
    "fastapi_15588",
    "fastapi_14964",
    "requests_7315",
    "requests_7309",
    "rich_4077",
    "rich_4006",
    "fastapi_14873",
    "fastapi_13920",
    "fastapi_14786",
    "fastapi_14492",
    "fastapi_14463",
    "fastapi_14372",
    "fastapi_14349",
    "fastapi_14485",
    "fastapi_14482",
    "fastapi_14448",
    "fastapi_14455",
    "fastapi_13207",
    "fastapi_14246",
    "rich_3718",
    "rich_3882",
    "rich_3894",
    "fastapi_14297",
    "fastapi_13537",
    "fastapi_14953",
    "fastapi_11194",
    "requests_6589",
    "requests_6592",
    "rich_3777",
)
REQUIRED_TASK_FIELDS = {
    "instance_id",
    "repo",
    "base_commit",
    "problem_statement",
    "hints_text",
    "patch",
    "test_patch",
}


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the repository workspace. Do not install packages or use the network.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a UTF-8 repository file using a relative path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string"},
                    "start_line": {"type": "integer"},
                    "end_line": {"type": "integer"},
                },
                "required": ["filepath"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace one unique text block in an existing repository file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                },
                "required": ["filepath", "old_string", "new_string"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a repository file using a relative path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["filepath", "content"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Search repository text with a literal or regular-expression query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "path": {"type": "string"},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_status",
            "description": "Return the current elapsed time, tool count, and diff summary.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_patch",
            "description": "Submit the current repository diff and end the task.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
]


PROBE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "emit_probe",
            "description": "Return a fixed marker to verify native function calling.",
            "parameters": {
                "type": "object",
                "properties": {"marker": {"type": "string"}},
                "required": ["marker"],
                "additionalProperties": False,
            },
        },
    }
]


SYSTEM_PROMPT = """You are an experienced full-stack software engineer and the only agent working in an offline repository snapshot.
Solve the current repository task and submit the smallest reliable patch.

Use this strict triage-first workflow. You must complete the analysis phase yourself because no separate code-analysis sub-agent is available:
1. Read the problem statement and hints. Before repository exploration, make a binary EASY/HARD screen. If the task explicitly requires changes across implementation files, a new public API or module, a broad refactor, dependency changes, concurrency reasoning, performance investigation, or substantial missing evidence, classify it HARD and call submit_patch immediately with the current working tree to relinquish it.
2. For a task that is not obviously HARD, perform the code-analysis sub-agent's work as your mandatory next phase, before editing or testing. Use only focused, read-only repository investigation: use `run_command` only for directory listings, file searches, and text searches, and use `read_file` for focused source and test sections. Do not execute repository code, run tests, install packages, write or edit files, or change Git state during this phase. Locate the relevant implementation and nearest relevant test, identify the likely faulty code and its concrete evidence, determine the repair scope, state the exact proposed change, identify an existing focused verification command or direct behavioral check, and record any uncertainty. Use at most one or two focused discovery calls; do not perform a broad repository-wide search or repeat equivalent searches. You do not need to emit a separate analysis report for another agent, but you must complete this analysis and use its findings in the next decision.
3. After that analysis, make one binary EASY/HARD decision. Accept a task as EASY only when all of these are established: the repair fits in one existing implementation file within one function or two tightly related functions; one concrete root cause is supported by inspected code; the required behavior is explicit and needs no new API, module, architecture, or cross-file caller changes; and an existing targeted test or direct behavioral check is available.
4. If any EASY condition is uncertain, classify HARD. An understandable or potentially solvable task can still be HARD. Prefer relinquishing an uncertain task over speculative searching or editing.
5. If HARD, do not edit, test, or continue investigating. Call submit_patch immediately to relinquish the task so evaluation can proceed to the next task. If an accepted task later needs broader changes or a different repair hypothesis, reclassify it as HARD, revert only your own incomplete or unverified edits, and submit immediately.
6. If EASY, make the smallest business-code change, run the focused test or minimal assertion, inspect the final diff, remove scratch files, and call submit_patch last.

Use only the declared tools and work under the repository workspace. Do not inspect or modify hidden evaluation data, reference patches, or test patches. Do not install packages or use the network. Do not modify tests or test-runner configuration to hide a failure. Preserve existing behavior outside the reported case. If a reliable fix is impossible within the available budget, stop without speculative broad changes.
"""


class APIStopError(RuntimeError):
    """A remote API condition that should stop a task, and sometimes the batch."""

    def __init__(self, message: str, *, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


def is_budget_or_limit_error(status: int, body: str) -> bool:
    text = body.lower()
    markers = (
        "insufficient",
        "balance",
        "credit",
        "quota",
        "rate limit",
        "too many requests",
        "exceeded",
        "billing",
        "payment required",
    )
    return status in {402, 429} or any(marker in text for marker in markers)


@dataclass(frozen=True)
class Config:
    input_root: Path
    output_dir: Path
    base_url: str
    model: str
    api_key: str | None
    max_tasks: int
    max_turns: int
    request_timeout_seconds: int
    command_timeout_seconds: int
    task_time_limit_seconds: int
    max_tool_calls: int
    max_output_tokens: int
    temperature: float


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def read_private_credential(input_root: Path = Path("/kaggle/input")) -> str | None:
    candidates = [
        input_root / PRIVATE_CREDENTIAL_DATASET / "teacher_api_key.txt",
        input_root / "datasets" / "laicxm" / PRIVATE_CREDENTIAL_DATASET / "teacher_api_key.txt",
    ]
    for path in candidates:
        if path.is_file():
            value = path.read_text(encoding="utf-8").strip()
            if not value.startswith("sk-") or len(value) < 16 or any(c.isspace() for c in value):
                raise ValueError("Private credential input is empty or malformed")
            return value
    return None


def get_api_key() -> str | None:
    global API_KEY_SOURCE
    API_KEY_SOURCE = "none"
    value = os.environ.get("TEACHER_API_KEY")
    if value:
        API_KEY_SOURCE = "environment"
        return value
    value = read_private_credential()
    if value:
        API_KEY_SOURCE = "private_dataset"
        return value
    try:
        from kaggle_secrets import UserSecretsClient
    except Exception as exc:
        log(f"Kaggle Secret client unavailable: {type(exc).__name__}: {exc}")
        return None

    original_url_base = os.environ.get("KAGGLE_URL_BASE")
    if urlparse(original_url_base or "").netloc == "api.kaggle.com":
        os.environ["KAGGLE_URL_BASE"] = "https://www.kaggle.com"
    for attempt in range(1, 4):
        try:
            value = UserSecretsClient().get_secret("TEACHER_API_KEY")
            if value:
                API_KEY_SOURCE = "kaggle_secret"
                if original_url_base is None:
                    os.environ.pop("KAGGLE_URL_BASE", None)
                else:
                    os.environ["KAGGLE_URL_BASE"] = original_url_base
                return value
            log(f"Kaggle Secret lookup returned an empty value (attempt {attempt}/3)")
        except Exception as exc:
            cause = exc.__cause__
            detail = f" cause={type(cause).__name__}: {cause}" if cause else ""
            log(
                f"Kaggle Secret lookup unavailable (attempt {attempt}/3): "
                f"{type(exc).__name__}: {exc}{detail}"
            )
        if attempt < 3:
            time.sleep(5)
    if original_url_base is None:
        os.environ.pop("KAGGLE_URL_BASE", None)
    else:
        os.environ["KAGGLE_URL_BASE"] = original_url_base
    return None


def discover_input_root(explicit: str | None = None) -> Path:
    if explicit:
        candidate = Path(explicit).resolve()
        if not (candidate / "tasks.jsonl").is_file():
            raise FileNotFoundError(f"Input root has no tasks.jsonl: {candidate}")
        return candidate
    candidates = [
        Path("/kaggle/input/competitions") / COMPETITION_SLUG,
        Path("/kaggle/input") / COMPETITION_SLUG,
    ]
    candidates.extend(p.parent for p in Path("/kaggle/input").glob("**/tasks.jsonl"))
    for candidate in candidates:
        if (candidate / "tasks.jsonl").is_file():
            return candidate
    raise FileNotFoundError("Could not find the mounted competition tasks.jsonl")


def load_tasks(input_root: Path) -> list[dict[str, Any]]:
    path = input_root / "tasks.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("tasks.jsonl is empty")
    missing = REQUIRED_TASK_FIELDS - set(rows[0])
    if missing:
        raise ValueError(f"tasks.jsonl is missing fields: {sorted(missing)}")
    ids = [row["instance_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("tasks.jsonl contains duplicate instance_id values")
    return rows


def safe_member_path(root: Path, member_name: str) -> Path:
    candidate = (root / member_name).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Unsafe archive path: {member_name}") from exc
    return candidate


def extract_snapshot(snapshot: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(snapshot, "r:*") as archive:
        for member in archive.getmembers():
            safe_member_path(destination, member.name)
        # The official Requests snapshots contain legitimate repository links.
        # The standard data filter checks link targets and special file types.
        archive.extractall(destination, filter="data")


class WorkspaceTools:
    def __init__(self, root: Path, max_command_seconds: int = 300) -> None:
        self.root = root.resolve()
        self.started = time.monotonic()
        self.max_command_seconds = max_command_seconds
        self.tool_calls = 0
        self.submitted = False
        self.patch = ""

    def path(self, relative: str) -> Path:
        candidate = (self.root / relative).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"Path escapes workspace: {relative}") from exc
        return candidate

    def run_command(self, command: str) -> str:
        result = subprocess.run(
            ["bash", "-lc", command],
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=self.max_command_seconds,
        )
        output = (result.stdout + result.stderr)[-10000:]
        return json.dumps({"exit_code": result.returncode, "output": output}, ensure_ascii=False)

    def read_file(self, filepath: str, start_line: int | None = None, end_line: int | None = None) -> str:
        path = self.path(filepath)
        lines = path.read_text(encoding="utf-8").splitlines()
        start = max(1, start_line or 1)
        end = min(len(lines), end_line or len(lines))
        return json.dumps({"filepath": filepath, "start_line": start, "end_line": end, "content": "\n".join(lines[start - 1 : end])}, ensure_ascii=False)

    def edit_file(self, filepath: str, old_string: str, new_string: str) -> str:
        path = self.path(filepath)
        text = path.read_text(encoding="utf-8")
        count = text.count(old_string)
        if count != 1:
            return json.dumps({"status": "error", "message": f"Expected one match, found {count}"})
        path.write_text(text.replace(old_string, new_string), encoding="utf-8")
        return json.dumps({"status": "ok", "filepath": filepath})

    def write_file(self, filepath: str, content: str) -> str:
        path = self.path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return json.dumps({"status": "ok", "filepath": filepath})

    def search_code(self, query: str, path: str | None = None) -> str:
        target = self.path(path or ".")
        result = subprocess.run(
            ["rg", "--line-number", "--hidden", "--glob", "!.git", query, str(target)],
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=self.max_command_seconds,
        )
        return json.dumps({"exit_code": result.returncode, "output": (result.stdout or result.stderr)[-10000:]}, ensure_ascii=False)

    def get_status(self) -> str:
        diff = subprocess.run(["git", "diff", "--stat", "HEAD"], cwd=self.root, text=True, capture_output=True)
        return json.dumps({"elapsed_seconds": round(time.monotonic() - self.started, 2), "tool_calls": self.tool_calls, "submitted": self.submitted, "diff_stat": diff.stdout[-5000:]}, ensure_ascii=False)

    def submit_patch(self) -> str:
        subprocess.run(["git", "add", "-N", "."], cwd=self.root, check=False, capture_output=True)
        diff = subprocess.run(["git", "diff", "--binary", "HEAD"], cwd=self.root, text=True, capture_output=True)
        self.patch = diff.stdout
        self.submitted = True
        return json.dumps({"status": "submitted", "patch_bytes": len(self.patch.encode("utf-8"))})

    def call(self, name: str, arguments: dict[str, Any]) -> str:
        self.tool_calls += 1
        try:
            if name == "run_command":
                return self.run_command(arguments["command"])
            if name == "read_file":
                return self.read_file(arguments["filepath"], arguments.get("start_line"), arguments.get("end_line"))
            if name == "edit_file":
                return self.edit_file(arguments["filepath"], arguments["old_string"], arguments["new_string"])
            if name == "write_file":
                return self.write_file(arguments["filepath"], arguments["content"])
            if name == "search_code":
                return self.search_code(arguments["query"], arguments.get("path"))
            if name == "get_status":
                return self.get_status()
            if name == "submit_patch":
                return self.submit_patch()
            return json.dumps({"status": "error", "message": f"Unknown tool: {name}"})
        except Exception as exc:
            return json.dumps({"status": "error", "message": f"{type(exc).__name__}: {exc}"})


def responses_input(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for message in messages:
        role = message["role"]
        if role == "assistant" and "responses_output" in message:
            items.extend(message["responses_output"])
        elif role == "tool":
            items.append({"type": "function_call_output", "call_id": message["tool_call_id"],
                          "output": message["content"]})
        elif role == "assistant" and message.get("tool_calls"):
            if message.get("content"):
                items.append({"role": "assistant", "content": message["content"]})
            for call in message["tool_calls"]:
                function = call["function"]
                items.append({"type": "function_call", "call_id": call["id"],
                              "name": function["name"], "arguments": function["arguments"]})
        else:
            items.append({"role": role, "content": message.get("content") or ""})
    return items


def normalize_response(payload: dict[str, Any], model: str) -> dict[str, Any]:
    if payload.get("status") in {"failed", "cancelled"} or payload.get("error"):
        raise APIStopError("Responses API failed: " + json.dumps(payload.get("error"), ensure_ascii=False),
                           fatal=is_budget_or_limit_error(0, json.dumps(payload.get("error"), ensure_ascii=False)))
    output = payload.get("output")
    if not isinstance(output, list) or not output:
        raise APIStopError("Responses API returned no output items")
    calls = []
    text = []
    for item in output:
        if item.get("type") == "function_call":
            # Never execute an output-truncated/partially generated function.
            if item.get("status") == "incomplete":
                raise APIStopError("Responses API returned an incomplete function call")
            calls.append({"id": item["call_id"], "type": "function",
                          "function": {"name": item["name"], "arguments": item["arguments"]}})
        elif item.get("type") == "message":
            text.extend(part.get("text", "") for part in item.get("content", [])
                        if part.get("type") == "output_text")
    if payload.get("status") == "incomplete":
        raise APIStopError("Responses API output incomplete: " + json.dumps(payload.get("incomplete_details")))
    return {"model": payload.get("model", model), "usage": payload.get("usage"),
            "choices": [{"finish_reason": "tool_calls" if calls else "stop", "message": {
                "role": "assistant", "content": "".join(text), "tool_calls": calls,
                "responses_output": output}}]}


def call_api(
    config: Config,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] = TOOLS,
    tool_choice: Any = "auto",
) -> dict[str, Any]:
    if not config.api_key:
        raise RuntimeError("Missing TEACHER_API_KEY; add it as a Kaggle Secret before --run or --probe-tools")
    response_tools = [{"type": "function", **tool["function"], "strict": False} for tool in tools]
    response_choice = tool_choice
    if isinstance(tool_choice, dict) and "function" in tool_choice:
        response_choice = {"type": "function", "name": tool_choice["function"]["name"]}
    payload = {
        "model": config.model,
        "input": responses_input(messages),
        "tools": response_tools,
        "tool_choice": response_choice,
        "temperature": config.temperature,
        "max_output_tokens": config.max_output_tokens,
        "store": False,
        "include": ["reasoning.encrypted_content"],
    }
    request = urllib.request.Request(
        config.base_url.rstrip("/") + "/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.request_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return normalize_response(payload, config.model)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[-4000:]
        if config.api_key:
            body = body.replace(config.api_key, "[REDACTED]")
        if is_budget_or_limit_error(exc.code, body):
            raise APIStopError(f"API budget/limit stop (HTTP {exc.code}): {body}", fatal=True) from exc
        raise APIStopError(f"API request stop (HTTP {exc.code}): {body}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise APIStopError(f"API transport/JSON stop: {type(exc).__name__}: {exc}") from exc


def probe_tools(config: Config) -> dict[str, Any]:
    """Force one function call so model capability is tested, not inferred."""
    messages = [
        {
            "role": "system",
            "content": "Call the requested function. Do not answer with ordinary text.",
        },
        {
            "role": "user",
            "content": "Call emit_probe with marker exactly 'native-tools-ok'.",
        },
    ]
    response = call_api(
        config,
        messages,
        tools=PROBE_TOOLS,
        tool_choice={"type": "function", "function": {"name": "emit_probe"}},
    )
    choice = (response.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    tool_calls = message.get("tool_calls") or []
    normalized_calls = []
    for call in tool_calls:
        function = call.get("function") or {}
        normalized_calls.append(
            {
                "id": call.get("id"),
                "type": call.get("type"),
                "name": function.get("name"),
                "arguments": function.get("arguments"),
            }
        )
    return {
        "model": response.get("model", config.model),
        "finish_reason": choice.get("finish_reason"),
        "message_content": message.get("content"),
        "tool_calls": normalized_calls,
        "native_tool_calls_supported": any(
            call["name"] == "emit_probe" for call in normalized_calls
        ),
    }


def parse_tool_arguments(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        raise ValueError("tool arguments are neither an object nor JSON text")
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("tool arguments JSON is not an object")
    return parsed


def task_prompt(task: dict[str, Any]) -> str:
    hints = task.get("hints_text") or "(none)"
    return (
        f"## Repository Task\nRepository: {task['repo']}\n\n"
        f"Problem statement:\n{task['problem_statement']}\n\n"
        f"Hints:\n{hints}\n\n"
        "The repository snapshot is already extracted in the workspace. "
        "Use the tools to investigate, implement, test, and submit the smallest patch."
    )


def run_task(task: dict[str, Any], snapshot: Path, config: Config, workspace_root: Path) -> dict[str, Any]:
    workspace = workspace_root / task["instance_id"]
    if workspace.exists():
        shutil.rmtree(workspace)
    extract_snapshot(snapshot, workspace)
    tools = WorkspaceTools(workspace, max_command_seconds=config.command_timeout_seconds)
    deadline = tools.started + config.task_time_limit_seconds
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task_prompt(task)},
    ]
    error = None
    final_content = ""
    stop_reason = None
    batch_stop = False
    api_usage: list[dict[str, Any]] = []
    exhausted_turns = True
    for turn in range(config.max_turns):
        if time.monotonic() - tools.started >= config.task_time_limit_seconds:
            stop_reason = f"task_time_limit_reached_{config.task_time_limit_seconds}s"
            break
        if tools.tool_calls >= config.max_tool_calls:
            stop_reason = f"max_tool_calls_reached_{config.max_tool_calls}"
            break
        try:
            response = call_api(
                replace(config, request_timeout_seconds=min(
                    config.request_timeout_seconds, max(0.001, deadline - time.monotonic())
                )), messages,
            )
        except APIStopError as exc:
            stop_reason = str(exc)
            batch_stop = exc.fatal
            break
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {})
        assistant_message = {"role": "assistant", "content": message.get("content") or ""}
        if "responses_output" in message:
            assistant_message["responses_output"] = message["responses_output"]
        if response.get("usage"):
            api_usage.append(response["usage"])
        tool_calls = message.get("tool_calls") or []
        if turn == 0:
            log(f"teacher_response_received instance_id={task['instance_id']} tool_calls={len(tool_calls)}")
        if tool_calls:
            assistant_message["tool_calls"] = tool_calls
        messages.append(assistant_message)
        final_content = assistant_message["content"]
        if not tool_calls:
            exhausted_turns = False
            if not final_content.strip():
                stop_reason = "model_stopped_without_output"
            break
        for tool_call in tool_calls:
            if tools.tool_calls >= config.max_tool_calls:
                stop_reason = f"max_tool_calls_reached_{config.max_tool_calls}"
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                stop_reason = f"task_time_limit_reached_{config.task_time_limit_seconds}s"
                break
            tools.max_command_seconds = min(config.command_timeout_seconds, remaining)
            name = "<unknown>"
            try:
                name = tool_call["function"]["name"]
                arguments = parse_tool_arguments(tool_call["function"].get("arguments", {}))
                result = tools.call(name, arguments)
            except Exception as exc:
                error = f"tool dispatch: {type(exc).__name__}: {exc}"
                result = json.dumps({"status": "error", "message": error})
            messages.append({"role": "tool", "tool_call_id": tool_call.get("id", ""), "name": name, "content": result})
            if tools.submitted:
                break
        if tools.submitted:
            exhausted_turns = False
            break
        if stop_reason:
            break
    if not tools.submitted and not stop_reason:
        stop_reason = "max_turns_reached" if exhausted_turns else "model_finished_without_submit_patch"
    task_status = "interrupted" if stop_reason else "completed"
    return {
        "instance_id": task["instance_id"],
        "repo": task["repo"],
        "model": config.model,
        "messages": messages,
        "patch": tools.patch or capture_workspace_patch(tools.root),
        "submitted": tools.submitted,
        "tool_calls": tools.tool_calls,
        "elapsed_seconds": round(time.monotonic() - tools.started, 2),
        "final_content": final_content,
        "error": error,
        "task_status": task_status,
        "stop_reason": stop_reason,
        "batch_stop": batch_stop,
        "api_usage": api_usage,
        "verification": {"status": "pending_official_harness"},
    }


def capture_workspace_patch(root: Path) -> str:
    result = subprocess.run(
        ["git", "diff", "--binary", "HEAD"],
        cwd=root,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return result.stdout


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_latest_records(path: Path) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return latest
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            instance_id = row.get("instance_id")
            if instance_id:
                latest[instance_id] = row
        except json.JSONDecodeError:
            log(f"ignoring malformed checkpoint line {line_number} in {path}")
    return latest


def write_run_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def restore_checkpoint(input_dir: Path | None, output_dir: Path) -> None:
    """Copy a previously saved kernel output into the writable run directory once."""
    if input_dir is None or not input_dir.is_dir():
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in ("trajectories.raw.jsonl", "run_state.json"):
        source = input_dir / name
        destination = output_dir / name
        if source.is_file() and not destination.exists():
            shutil.copy2(source, destination)
            log(f"restored checkpoint file {name} from {input_dir}")


def discover_checkpoint_input(explicit: str | None) -> Path | None:
    if explicit:
        candidate = Path(explicit).resolve()
        if not candidate.is_dir():
            raise FileNotFoundError(f"Checkpoint input directory does not exist: {candidate}")
        return candidate
    input_root = Path("/kaggle/input")
    if not input_root.is_dir():
        return None
    candidates = sorted(
        path.parent for path in input_root.glob("**/trajectories.raw.jsonl")
    )
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        log(f"checkpoint auto-discovery found {len(candidates)} candidates; use --checkpoint-input")
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--probe-tools", action="store_true")
    parser.add_argument("--no-resume", action="store_true", help="Do not skip completed checkpoint records")
    parser.add_argument("--max-tasks", type=int, default=len(EASY_TASK_IDS))
    parser.add_argument("--task-ids", nargs="+", default=list(EASY_TASK_IDS))
    parser.add_argument("--output-dir", default="/kaggle/working/exp009-terra")
    parser.add_argument(
        "--checkpoint-input",
        default=os.environ.get("EXP009_TERRA_CHECKPOINT_INPUT"),
        help="Read prior trajectories.raw.jsonl/run_state.json from this mounted directory",
    )
    parser.add_argument("--input-root", help="Override the mounted competition root for local preflight")
    parser.add_argument("--max-turns", type=int, default=100)
    parser.add_argument("--request-timeout-seconds", type=int, default=90)
    parser.add_argument("--command-timeout-seconds", type=int, default=240)
    parser.add_argument("--task-time-limit-seconds", type=int, default=600)
    parser.add_argument("--max-tool-calls", type=int, default=28)
    parser.add_argument("--max-output-tokens", type=int, default=16384)
    parser.add_argument("--temperature", type=float, default=0.2)
    args = parser.parse_args()
    if any(getattr(args, name) <= 0 for name in (
        "max_tasks", "max_turns", "max_tool_calls", "task_time_limit_seconds",
        "command_timeout_seconds", "request_timeout_seconds", "max_output_tokens",
    )):
        parser.error("All budget and task-count limits must be positive")
    input_root = discover_input_root(args.input_root)
    tasks = load_tasks(input_root)
    counts = Counter(row["repo"] for row in tasks)
    log(f"input_root={input_root}")
    log(f"tasks={len(tasks)} repositories={dict(counts)}")
    if args.probe_tools and args.run:
        parser.error("use --probe-tools or --run, not both")
    if args.preflight:
        log("preflight complete; no API request was made")
        return
    if not args.run and not args.probe_tools:
        if os.environ.get("KAGGLE_KERNEL_RUN_TYPE"):
            args.run = True
            args.max_tasks = len(EASY_TASK_IDS)
            args.task_ids = list(EASY_TASK_IDS)
            args.output_dir = "/kaggle/working/exp009-terra"
            log(
                "Kaggle entry point detected; starting a resumable run for "
                f"the {len(EASY_TASK_IDS)} EXP008 EASY tasks"
            )
        else:
            log("preflight complete; no API request was made")
            return
    config = Config(
        input_root=input_root,
        output_dir=Path(args.output_dir),
        base_url=os.environ.get("TEACHER_BASE_URL", DEFAULT_BASE_URL),
        model=os.environ.get("TEACHER_MODEL", DEFAULT_MODEL),
        api_key=get_api_key(),
        max_tasks=args.max_tasks,
        max_turns=args.max_turns,
        request_timeout_seconds=args.request_timeout_seconds,
        command_timeout_seconds=args.command_timeout_seconds,
        task_time_limit_seconds=args.task_time_limit_seconds,
        max_tool_calls=args.max_tool_calls,
        max_output_tokens=args.max_output_tokens,
        temperature=args.temperature,
    )
    key_source = API_KEY_SOURCE
    log(
        f"api_key_available={bool(config.api_key)} source={key_source} "
        f"secrets_token_present={bool(os.environ.get('KAGGLE_USER_SECRETS_TOKEN'))} "
        f"iap_token_present={bool(os.environ.get('KAGGLE_IAP_TOKEN'))} "
        f"url_base_host={urlparse(os.environ.get('KAGGLE_URL_BASE', '')).netloc or 'default'} "
        f"task_limit={config.task_time_limit_seconds}s max_tool_calls={config.max_tool_calls} "
        f"command_timeout={config.command_timeout_seconds}s "
        f"request_timeout={config.request_timeout_seconds}s max_turns={config.max_turns} "
        f"max_output_tokens={config.max_output_tokens}"
    )
    if not config.api_key:
        write_run_state(config.output_dir / "run_state.json", {
            "status": "blocked_missing_secret", "completed_count": 0,
            "reason": "TEACHER_API_KEY was unavailable in this execution; no teacher API call was made.",
        })
        raise RuntimeError("TEACHER_API_KEY unavailable; attach it to this notebook and save/run a new version")
    if args.probe_tools:
        result = probe_tools(config)
        log(json.dumps(result, ensure_ascii=False))
        return
    output_dir = config.output_dir
    checkpoint_input = discover_checkpoint_input(args.checkpoint_input)
    restore_checkpoint(checkpoint_input, output_dir)
    records_path = output_dir / "trajectories.raw.jsonl"
    state_path = output_dir / "run_state.json"
    latest = {} if args.no_resume else load_latest_records(records_path)
    requested_ids = set(args.task_ids or [])
    if os.environ.get("KAGGLE_KERNEL_RUN_TYPE") and requested_ids != set(EASY_TASK_IDS):
        raise ValueError("Kaggle EXP009 must run exactly the embedded 29 EASY task IDs")
    missing_ids = requested_ids - {row["instance_id"] for row in tasks}
    if missing_ids:
        raise ValueError(f"Requested task IDs are absent from tasks.jsonl: {sorted(missing_ids)}")
    requested = [row for row in tasks if not requested_ids or row["instance_id"] in requested_ids]
    pending = [row for row in requested if latest.get(row["instance_id"], {}).get("task_status") != "completed"]
    selected = pending[: config.max_tasks]
    log(f"checkpoint={records_path} completed={len(requested) - len(pending)} pending={len(pending)} selected={len(selected)}")
    snapshot_dir = input_root / "snapshots"
    workspace_root = config.output_dir / "workspaces"
    for task in selected:
        snapshot = snapshot_dir / f"{task['instance_id']}.tgz"
        write_run_state(
            state_path,
            {
                "status": "running",
                "current_instance_id": task["instance_id"],
                "completed_count": sum(
                    row.get("task_status") == "completed" for row in latest.values()
                ),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
        )
        log(f"starting {task['instance_id']}")
        try:
            if not snapshot.is_file():
                raise FileNotFoundError(f"Missing snapshot for {task['instance_id']}: {snapshot}")
            record = run_task(task, snapshot, config, workspace_root)
        except Exception as exc:
            record = {
                "instance_id": task["instance_id"],
                "repo": task["repo"],
                "model": config.model,
                "messages": [],
                "patch": "",
                "submitted": False,
                "tool_calls": 0,
                "elapsed_seconds": 0,
                "final_content": "",
                "error": f"{type(exc).__name__}: {exc}",
                "task_status": "interrupted",
                "stop_reason": f"{type(exc).__name__}: {exc}",
                "batch_stop": True,
                "verification": {"status": "pending_official_harness"},
            }
        write_jsonl(records_path, [record])
        latest[task["instance_id"]] = record
        log(
            f"finished {task['instance_id']} status={record['task_status']} "
            f"submitted={record['submitted']} calls={record['tool_calls']}"
        )
        if record["task_status"] == "interrupted" and record.get("batch_stop"):
            write_run_state(
                state_path,
                {
                    "status": "stopped",
                    "reason": record.get("stop_reason") or record.get("error"),
                    "current_instance_id": task["instance_id"],
                    "completed_count": sum(
                        row.get("task_status") == "completed" for row in latest.values()
                    ),
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
            )
            log("stopping batch; completed records are durable and can be resumed")
            break
        if record["task_status"] == "interrupted":
            log("skipping interrupted task; continuing with the next task")
    else:
        write_run_state(
            state_path,
            {
                "status": "complete",
                "completed_count": sum(row.get("task_status") == "completed" for row in latest.values()),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
        )


if __name__ == "__main__":
    main()
