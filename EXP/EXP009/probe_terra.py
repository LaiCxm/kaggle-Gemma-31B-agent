"""Probe the supplied teacher endpoint; read the key from a process environment."""

import json
import os
from pathlib import Path
import re
import time
import requests


BASE = "https://api.schyler.top/v1"
MODEL = "gpt-6.1-terra"
OUT = Path(__file__).parent / "outputs" / "terra-api-probe.json"


def main():
    key = os.environ.get("TEACHER_API_KEY", "").strip()
    if not key or any(c.isspace() for c in key):
        raise ValueError("Missing or malformed API credential")
    session = requests.Session()
    session.proxies.update({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    results = {"base_url": BASE, "requested_model": MODEL, "probes": []}
    archive_path = OUT.with_name("terra-api-probe-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + ".json")

    def record(method, route, payload=None):
        started = time.monotonic()
        response = session.request(method, BASE + route, headers=headers, json=payload,
                                   timeout=90, allow_redirects=False)
        entry = {"route": route, "http_status": response.status_code,
                 "elapsed_seconds": round(time.monotonic() - started, 2)}
        try:
            data = response.json()
        except ValueError:
            data = {"error": {"message": "Non-JSON response: " + response.text[:300]}}
        if route == "/models" and response.ok:
            entry["matching_ids"] = [m.get("id") for m in data.get("data", [])
                                     if "terra" in m.get("id", "").lower()]
        elif response.ok:
            entry.update(model=data.get("model"), status=data.get("status"), usage=data.get("usage"),
                         output=data.get("output"), choices=data.get("choices"))
        else:
            entry["error"] = data.get("error", data)
        text = json.dumps(entry, ensure_ascii=False).replace(key, "[REDACTED]")
        entry = json.loads(re.sub(r"sk-[A-Za-z0-9_-]{16,}", "[REDACTED]", text))
        results["probes"].append(entry)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        archive_path.write_text(OUT.read_text(encoding="utf-8"), encoding="utf-8")
        print(json.dumps(entry, ensure_ascii=True), flush=True)
        return response.status_code, data

    record("GET", "/models")
    params = {"type": "object", "properties": {"marker": {"type": "string"}},
              "required": ["marker"], "additionalProperties": False}
    tool = {"type": "function", "name": "emit_probe", "description": "Emit the requested marker.",
            "parameters": params, "strict": False}
    messages = [{"role": "system", "content": "Call the requested function; do not answer in text."},
                {"role": "user", "content": "Call emit_probe with marker exactly native-tools-ok."}]
    payload = {
        "model": MODEL, "input": messages, "tools": [tool], "store": False,
        "tool_choice": {"type": "function", "name": "emit_probe"},
        "max_output_tokens": 16384, "temperature": 0.2,
        "include": ["reasoning.encrypted_content"],
    }
    status, data = record("POST", "/responses", payload)
    if status in {400, 422, 502}:
        payload.pop("temperature", None)
        status, data = record("POST", "/responses", payload)
    if status == 502:
        status, data = record("POST", "/responses", {
            "model": MODEL, "input": "Reply only OK.", "max_output_tokens": 256,
        })
    calls = [item for item in data.get("output", []) if item.get("type") == "function_call"]
    if status == 200 and calls:
        followup = messages + data["output"] + [{"type": "function_call_output",
                    "call_id": item["call_id"], "output": '{"marker":"native-tools-ok"}'} for item in calls]
        followup.append({"role": "user", "content": "The tool succeeded. Reply only PROBE_OK."})
        record("POST", "/responses", {"model": MODEL, "input": followup, "tools": [tool],
            "tool_choice": "none", "store": False, "max_output_tokens": 16384,
            "temperature": 0.2, "include": ["reasoning.encrypted_content"]})
    elif status in {400, 404, 405, 422}:
        record("POST", "/chat/completions", {"model": MODEL, "messages": messages,
            "tools": [{"type": "function", "function": {k: v for k, v in tool.items()
                      if k not in {"type", "strict"}}}],
            "tool_choice": {"type": "function", "function": {"name": "emit_probe"}},
            "max_tokens": 16384, "temperature": 0.2})
    session.close()
    key = None


if __name__ == "__main__":
    main()
