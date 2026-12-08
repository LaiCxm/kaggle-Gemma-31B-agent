"""Render the private screening kernel from the immutable EXP003 V2 archive."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "EXP" / "EXP008"
REFERENCE = ROOT / "EXP" / "EXP003" / "outputs" / "v2" / "triage_submission"


def build(resume_dir=None):
    bundle = {p.relative_to(REFERENCE).as_posix(): p.read_text(encoding="utf-8")
              for p in sorted(REFERENCE.rglob("*")) if p.is_file()}
    original = dict(bundle)
    prompt = bundle["prompts/system.md"]
    prompt = prompt.replace("Solve the current repository task and submit the smallest reliable patch.",
                            "Screen the current repository task as EASY or HARD; do not solve or modify it.")
    prompt = prompt.replace("call submit_patch immediately without calling the analyzer",
                            "call report_triage with HARD and a brief reason immediately without calling the analyzer")
    start = prompt.index("5. If the task is HARD,")
    prompt = prompt[:start] + """5. If HARD, call report_triage with classification HARD, a concise reason, and any already-inspected evidence (an empty evidence list is allowed for an obvious issue-only rejection). Stop immediately.
6. If EASY, call report_triage with classification EASY, the concrete root cause, exact proposed local change, and the existing focused verification command in the reason. Include inspected source/test paths and symbols in evidence. Stop immediately; do not implement or test the repair.

This is a screening-only adaptation of EXP003 V2. Preserve its extremely conservative acceptance rule. Reading test code to identify an existing check is allowed; running tests is not. Do not execute repository programs, install dependencies, create/edit files, collect patches, or submit a grading entry. Reference solutions and hidden tests are unavailable.

run_command is a read-only command adapter, not a shell. Supported commands: pwd; ls [-la] [path]; find [path] [-maxdepth N] [-type f] [-name GLOB]; rg --files [path]; rg/grep [-n] [-i] [-F] [-l] [-g GLOB] PATTERN [path]; cat file; sed -n 'START,ENDp' file; head/tail [-n N] file. A single optional pipe to head/tail may truncate output. No shell operators, Python, test runners, scripts, or git commands are available. Use read_file for source inspection. Always call report_triage before your final response.
"""
    bundle["prompts/system.md"] = prompt
    agent = bundle["agent.yaml"]
    agent = re.sub(r"^  - (?:edit_file|write_file|submit_patch)\s*\n", "", agent, flags=re.M)
    agent = agent.replace("  - get_status\n", "  - get_status\n  - report_triage\n")
    bundle["agent.yaml"] = agent
    source = (EXP / "kernel" / "screen_public_tasks.py").read_text(encoding="utf-8")
    policy_sha = hashlib.sha256((json.dumps(bundle, sort_keys=True) + source).encode()).hexdigest()
    records = []
    if resume_dir:
        for p in sorted((Path(resume_dir) / "records").glob("*.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            if r["policy_sha256"] != policy_sha:
                raise ValueError(f"Resume policy differs: {p}")
            records.append(r)
        if not records:
            raise ValueError("Requested resume directory contains no task records")
    rendered = source.replace("AGENT_BUNDLE = {}  # Filled by build_kernel.py from the archived V2 configuration.",
                              "AGENT_BUNDLE = " + repr(bundle))
    rendered = rendered.replace("RESUME_RECORDS = []", "RESUME_RECORDS = " + repr(records))
    rendered = rendered.replace('POLICY_SHA256 = ""', 'POLICY_SHA256 = "' + policy_sha + '"')
    compile(rendered, "run_exp008.py", "exec")
    (EXP / "kernel" / "run_exp008.py").write_text(rendered, encoding="utf-8")
    for name, text in bundle.items():
        p = EXP / "agent" / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8", newline="\n")
    manifest = {"policy_sha256": policy_sha, "reference": str(REFERENCE), "resume_records": len(records),
                "reference_sha256": {n: hashlib.sha256(t.encode()).hexdigest() for n, t in original.items()},
                "changed_reference_files": [n for n in bundle if bundle[n] != original[n]]}
    (EXP / "outputs" / "build_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return bundle, policy_sha


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--resume-dir")
    build(parser.parse_args().resume_dir)
