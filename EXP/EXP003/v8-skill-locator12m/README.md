# EXP003 V8 skill-locator12m

Local candidate prepared on 2026-11-14, based on the preserved V7 user-rewrite
archive (SHA256 `b0bb6dff59c14cbd48136189bd976b5fb3adeb2671f95cf30f5209efe00399cd`).

The main prompt contains only the English translation of the user's prose.
With explicit user approval, its first workflow step now says to load the
code-locator skill and execute its script instead of executing it via
run_command. The appended locator explanation and encoded payload are removed.
The complete Chinese counterpart is `outputs/prompt-zh.md`.

The root YAML registers one skill, `skills/code-locator`. Its required
`SKILL.md` describes the input and invocation; `scripts/locate_code.py` contains
the standard-library locator. The official skill tools load its instructions
and run the script. Script source is not embedded in the main prompt.
ADK still adds its own skill-tool guidance and loaded skill instructions to
the model context; this migration does not eliminate skill-related tokens.

## Preserved configuration

- Root/child model: gemma-4-31b-it-qat-w4a16-ct; no LoRA.
- Same read-only code_analyzer_agent and unchanged child prompt.
- 12 minutes/task, 40 tool calls, 100 turns, 600-second command timeout.
- Root output/thinking: 16384/4096; child: 4096/1024.
- Temperature 0.2, top_p 0.95.
- User prose still literally says not to accept merely because a task can fit
  within ten minutes; this is distinct from the actual 12-minute runtime cap.

Only agent.yaml and prompts/system.md changed among the original seven files;
the two skill files were added. Existing V7 archives remain unchanged.
ZIP: nine files, 7628 bytes, SHA256
`263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc`.

## Verification and adversarial review

`outputs/preflight.json` records 33 passing checks, including a group of 21
migrated core regression tests. Original V7 Linux tests also passed (29/29).
Evidence is in `outputs/verification.log`, `outputs/migrated-core-tests-linux.log`,
`outputs/core-tests-linux.log` and `outputs/skill-smoke-result.json`.

Real google-adk 1.34.0 and adk-submission 0.2.13 compiled the agent tree.
The actual load_skill and run_skill_script tools executed the locator through
adk-eval-core 0.1.0's unmodified AdkSandboxCodeExecutor, using a disposable WSL
Ubuntu-2204 workspace as the local sandbox transport. The example in SKILL.md
was parsed as nested JSON and actually executed. Missing SKILL.md and a
mismatched skill name were rejected by the compiler. Invalid/empty/oversized
input, traversal, Unicode, shell metacharacters, a missing script and a missing
argument were checked. Workspace file hashes remained unchanged after execution;
the official executor's temporary files and owned fixture were removed.

Review found and fixed:

1. The old main prompt named the wrong execution tool for an official skill.
   The user approved the single entry-wording correction.
2. ADK changes cwd to a temporary directory. The script explicitly scans
   /workspace, accepts JSON through --anchors, and preserves isolated Python
   execution (-I -S) for its locator process.
3. The official executor creates .adk_exec_<8 hex>.py inside /workspace.
   The locator excludes only that exact scratch-file pattern so embedded input
   cannot become false code evidence. Other core logic and bounds are unchanged.
4. A nested JSON example initially lost its escaping during generation.
   It is now preserved by a raw bytes literal and executed by the smoke test.

The compiler test registers placeholders for the nine business tools; they are
never executed. No LLM is loaded or called. This is compatibility/local behavior
verification, not a full Kaggle Docker task run, official scoring verifier, or
proof of improved model adherence, context use, time, or score. At the time of
local validation, no Kaggle push or scoring submission had been made. See the
submission record below for the subsequent submission. Twelve minutes per
task still does not guarantee that the whole hidden evaluation fits twelve hours.

The validation environment is isolated under the preceding V7 outputs directory;
its installed versions are saved in `outputs/validation-environment.json`.
It is not included in submission.zip. Rebuild with build_candidate.py, then run
verify_candidate.py with that validation environment's Python.

## Official scoring submission — 2026-11-14

- Submitted at 2026-11-14 23:55:21.157 Asia/Shanghai (15:55:21.157 UTC).
- Submission reference: **58348309**.
- Kernel: https://www.kaggle.com/code/laicxm/exp003-v8-skill-locator-12m
- Kernel version 1, ID 145025348; CPU-only packaging completed successfully.
- Downloaded cloud ZIP passed CRC, exact nine-file/single-31B checks and a
  byte-for-byte comparison with the frozen local archive. SHA256 remains
  `263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc`.
- Actual runtime configuration remains 12 minutes/task, 40 calls, 100 turns,
  600-second command timeout; main prompt, analyzer and skill are unchanged.
- Scoring request was issued once through `competition_submit_code`, pinned
  to kernel version 1. The returned reference was confirmed in the submission
  list at 23:55:36 Asia/Shanghai: **PENDING**, no public score or reported error.
  Acceptance does not confirm hidden-runtime compatibility or a successful score.
- Submission precheck allowed one attempt and had no pending submission.
  Weekly research was refreshed in `docs/Idea_Research/weekly-2026-11-14.md`.
  Community reports leave possible hidden skill-runtime differences unresolved;
  no fallback or unapproved strategy change was introduced.

Evidence: `outputs/kernel-push-2026-11-14.json`, `kernel-status-2026-11-14.json`,
`remote-verification.json`, `immediate-pre-submit.json`,
`submission-attempt-2026-11-14.json`, `submission-status-2026-11-14.json`.

## Scoring outcome — checked 2026-11-15

Submission 58348309 is now COMPLETE with an empty public score and the official
error `Your submission notebook exceeded the allowed runtime`. This is an
unscored timeout failure, not a zero score or successful evaluation. The API
does not identify per-task screening, solve or verification costs, so the cause
within the overall runtime cannot be isolated from this response alone.
Evidence: `outputs/scoring-result-2026-11-15.json`. No prompt, budget, archive or
model changes were made, and no repeat submission was issued during this check.
