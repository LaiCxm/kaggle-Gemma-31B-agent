# EXP009: Qwen teacher trajectories for the 29 EASY candidates

This is a data-generation experiment. It uses the SiliconFlow OpenAI-compatible
Qwen API against the 29 tasks classified as `EASY` by EXP008's 31B screening
run. It does not submit a competition entry and it does not train LoRA.

The run is resumable and stores one durable JSONL record per task. A task is
eligible for later SFT only after the official public-task verifier confirms its
patch; an EASY classification alone is not a success label.

## Fixed task and budget policy

- model: `Qwen/Qwen3.8-27B`
- tasks: exactly the 29 EXP008 EASY instance IDs embedded in the kernel
- per-task session limit: 600 seconds (10 minutes)
- per-task tool-call limit: 28
- per-command execution timeout: 240 seconds
- maximum conversation turns: 100
- API request timeout: 90 seconds
- output checkpoint: `/kaggle/working/exp009/trajectories.raw.jsonl`
- credential input: private dataset `laicxm/exp009-siliconflow-credentials`;
  the key is read at runtime, not embedded in the kernel source or its metadata.
  The API confirmed `isPrivate: true` before kernel launch. Keep this dataset
  private; it is a credential input, not part of the training corpus.

The existing EXP005 prompt and tool format are retained. The current API output
cap remains 16,384 tokens because it was not changed by this experiment request;
it is recorded in the run metadata and can be tested separately later.

## Resume

Attach the output of a previous kernel as a Dataset. The kernel discovers a
unique mounted `trajectories.raw.jsonl` and restores it into writable working
storage. Completed task records are skipped; interrupted records remain visible
and are retried on a later run. Balance and quota errors stop the batch after
durably saving prior records.

## Final result: v5 stopped early (2026-11-01)

Kaggle reports `COMPLETE`, but `run_state.json` reports `stopped`.
The task loop ran from 14:13:50 to 14:19:19 Asia/Shanghai (about 5m29s).
Of the 29 selected tasks, three have records, two received teacher responses,
zero submitted a patch, and 26 were never attempted. All saved patches are empty;
there are zero successful SFT examples from this run. Official verification was
not run, so no official pass rate is reported.

- `fastapi_15588`: interrupted after 162.31 seconds and seven tool calls by an
  API read timeout; no patch submitted.
- `fastapi_14964`: interrupted after 146.37 seconds and two tool calls by an
  API read timeout; no patch submitted.
- `requests_7315`: snapshot extraction rejected the link
  `./tests/certs/mtls/client/ca` before any teacher call. The outer exception
  handler marked this error fatal and stopped the batch.

No balance/quota error was observed. The two API failures hit the 90-second
request timeout, not the 600-second per-task budget. Raw partial trajectories
are preserved; `completed_count=0` means all 29 tasks remain eligible for retry
under the existing resume policy. No rerun or training has been launched.

Evidence: `outputs/results-v5.json`, `outputs/v5-cloud-final.log`, and
`outputs/run-v5/exp009/{run_state.json,trajectories.raw.jsonl}`. The result audit
checked JSON parsing, unique task IDs against the embedded 29-task selection,
tool limits, the state counter, empty patches, and absence of a plaintext key
pattern in the downloaded raw trajectories.

## Historical startup verification (2026-11-01)

**At startup, v5 ran with the private credential input.** The live cloud log
confirmed `api_key_available=True source=private_dataset`, exactly 29 pending
tasks, and a real teacher response for `fastapi_15588` with two tool calls at
2026-11-01 14:14:23 Asia/Shanghai. This confirms startup and model connectivity,
not batch completion or a successful repair. See `outputs/v5-startup-evidence.json`
and `outputs/v5-live-startup.jsonl`. The Secret-based failures below are history.

Kernel URL slug: `laicxm/exp009-qwen-29-easy-trajectory-generation`.
Kernel ID: `142057014`. Both v1 and v2 stopped before a teacher API request.
The v2 cloud log returned `No user secrets exist for kernel id 142057014 and
label SILICONFLOW_API_KEY`, despite the reported UI attachment. This does not
establish whether the secret was attached to a different draft, a different
notebook, or was not included in the saved version.

V3 was also verified against the cloud log and stopped with the same missing
secret response. It explicitly reports ERROR and saves `blocked_missing_secret`
rather than pretending the trajectory batch completed. It generated zero
teacher trajectories and made zero teacher API requests. Nine local tests passed,
and the downloaded remote source matched the local source. Evidence is saved in
`outputs/v3-startup-evidence.json`, `outputs/v3-cloud-log.txt`, and
`outputs/remote-v3-source-check.json`.

For the older Secret-based launch path, after attaching the existing secret in this exact notebook's editor, use
`Save Version` -> `Save & Run All`. A RUNNING/COMPLETE kernel status alone is
insufficient: the startup log must show `api_key_available=True`, followed by a
task record containing actual model messages and tool calls.

The corrected entry point defaults to only the fixed 29 tasks in both explicit
CLI and automatic Kaggle execution, writes to `exp009`, rejects nonpositive
budgets, checks the tool cap within multiple calls returned by one response,
and caps request/command timeouts at the task's remaining budget. Missing
credentials stop before snapshot extraction; such a startup failure is not
written as a teacher trajectory. Local tests use mocked API responses and do
not establish real API availability or successful task verification.
