# EXP012: 31B + EXP011 final LoRA, eight held-out public tasks

Authorized evaluation only: no retraining, untuned model comparison, or leaderboard submission.
GPU work runs exclusively on Kaggle with four NVIDIA L4 GPUs.

## Frozen inputs

- Base: `google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2`.
  This is the same BF16 QAT counterpart used in EXP011 training, served with vLLM TP=4.
- Adapter: final `exp011/adapter` from version 1 of
  `laicxm/exp011-31b-easy13-lora-5ep`, not the earlier single-task EXP010 adapter.
  Required weight SHA256: `1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562`.
- Exactly eight tasks, all disjoint from the 13 EXP011 training tasks:
  `fastapi_14372`, `fastapi_11194`, `rich_3718`, `rich_3894`, `requests_6592`,
  `fastapi_13207`, `requests_6589`, `fastapi_14297`.
- System prompt and four tool schemas copied directly from EXP011's training data;
  actual implementations and environment preparation use the official SWEGemma package.
  No subagent, skill, triage rule, teacher solution, reference patch, or grader test is
  added to the model conversation. Thinking is disabled to match training.

## No artificial task budgets

Per user correction: no per-task timer, turn/tool cap, command/request timeout,
or output-token budget. A small custom conversation loop avoids the ADK runner's
otherwise implicit 500-turn and continuation-nudge limits. It calls the local
OpenAI-compatible vLLM endpoint and the official bound tools; it never calls an
external teacher API. Generation configuration is `vllm` so a model-side default
small output cap is not inherited. Native 32768-token context and Kaggle's
43200-second session lifetime remain physical/platform boundaries.

Runtime read_file/output truncation uses the official tool format. Engine batch
size and eager execution control GPU allocation, not the number of solution steps.
Dependency/model startup has operational health timeouts outside the task loop.

## Records and grading

`/kaggle/working/exp012` stores:

- `task_metrics.csv`, `records/<task>.json`: setup, agent, model, tools, verifier and
  total seconds; model request/response counts; all attempted tool calls including
  submit and failed calls; token usage; terminal reason and test status.
- `events/<task>.jsonl`: initial prompt, complete model responses, tool call start
  and finish plus actual returned observations, flushed/fsynced each event.
- `patches/<task>.patch`, `verification/<task>.json`: frozen candidate patch and
  official `verify_task` output from a fresh independent snapshot.
- `model_server.log`, worker logs, input hashes, server command, runtime versions,
  runtime no-budget/JUnit checks and model adapter registration.

Each record is atomically persisted throughout solving; no later tool is executed
after submit_patch. A natural final answer or model/context error freezes the
current partial patch and records that it was not formally submitted. The official
verifier decides whether it works. No empty patch is counted as PASS. Missing,
failed and infrastructure-error tasks remain in the fixed eight-task denominator.
This is a public held-out evaluation, not a leaderboard score.

Platform hard termination can prevent export of the last writes; local flushes do
not guarantee Kaggle output recovery. A hung command can consume the entire session
under the requested unrestricted policy. Finished results are retained individually.

## Execution and checks

Run CPU-only `test_evaluation.py`, then `build_kernel.py` and push `kernel/` via
Kaggle API with explicit `acc="NvidiaL4", timeout="43200"`. Only one GPU evaluation
kernel is required. The remote source must match the frozen local payload.

The CPU suite covers all-pass/all-fail/mixed/missing/failing-patch verdicts, data
leakage fields and cohort overlap, malformed/unknown tools, submission terminality,
counts above 100 turns / 40 tools, context exhaustion, interrupted atomic writes,
and exact training prompt/tool reuse. Real 31B compatibility, memory fit and task
success require the cloud run; CPU checks cannot establish these.

## Final v1 outcome (2026-11-19)

Kaggle COMPLETE, all eight tasks ended. All 51 artifacts are in
`outputs/final-v1`; `analyze_evaluation.py` checks their hashes, event counts,
timings, adapter identity and raw verifier results. It generated 173 successful
consistency checks and `analysis_report.md` / `audit.json`.

Raw pass count is one of eight, with substantial interpretation limits:

- `rich_3894` passed (42 passed, 4 skipped).
- `fastapi_14372` and `rich_3718` have confirmed product failures in their patches.
- `fastapi_11194` and `fastapi_13207` exhausted 32768-token context after 258 / 314
  tool calls and produced no patch. Repeated nonexistent file reads consumed
  73.86% of total solving time; there was no per-task time-budget termination.
- The three submitted patches for `requests_6592`, `requests_6589` and
  `fastapi_14297` remain inconclusive: verification encountered missing/recursive
  httpbin fixtures or missing `inline_snapshot`. Requests commands also imported
  the host installed package rather than modified repository source. The raw FAIL
  flags are retained, without claiming these three patches are correct or wrong.

Solving time totaled 5695.91 seconds; 655 returned model turns, 657 model requests
and 655 attempted tool calls. The last task finished 6465.31 seconds after script
start, including setup/model loading but excluding queue time. No untuned control
was run; this result cannot establish a causal LoRA improvement or degradation.
No environment repair, model rerun, new training, or leaderboard submission was
performed during this result review.
