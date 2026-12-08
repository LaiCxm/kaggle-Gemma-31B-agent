# EXP009 Terra teacher variant

This isolated variant preserves the EXP009 Qwen source and its previous outputs.
It changes the teacher endpoint and request protocol for the user-authorized
`gpt-6.1-terra` run. It generates trajectories, not LoRA weights or a leaderboard
submission. Official public-task verification is still required before treating
a trajectory as a successful training example.

## Fixed configuration

- API base: `https://api.schyler.top/v1` (the user-supplied third-party service).
- Model ID: `gpt-6.1-terra`, confirmed in the authenticated `/models` response.
  The supplied spelling `gpt6.1-terra` returned `model_not_found`; no other model
  has been selected as a fallback.
- Protocol: `/responses`, with the existing tools converted to Responses format.
- Tasks: the exact same 29 EXP008 EASY instance IDs.
- Prompt, tool capabilities, and EASY/HARD policy: unchanged from EXP009.
- Time: 600 seconds per task; 240 seconds per command; 90 seconds per API request.
- Limits: 28 tool calls, 100 turns, and 16,384 maximum output tokens per request.
- Temperature: 0.2, unchanged; no reasoning-effort override was added.
- Runtime: Kaggle CPU, internet enabled, 12-hour session limit.
- Output: `/kaggle/working/exp009-terra/trajectories.raw.jsonl` and `run_state.json`.
- Credentials: private Dataset `laicxm/exp009-terra-credentials`, runtime file
  `teacher_api_key.txt`. The source and kernel metadata contain no API key.

## Necessary compatibility and failure repairs

The adapter preserves Responses output items, including encrypted reasoning, on
subsequent turns and associates tool results using `call_id`. Optional tool
parameters remain optional. Per-request usage is saved in each raw task record.
Incomplete function calls or incomplete responses are not executed as completed
outputs. Existing deadline, tool-limit, checkpoint, and quota-stop behavior is
retained.

Snapshot extraction now uses Python's `tarfile` data filter: repository-internal
links are supported, while paths/links escaping the workspace and special files
are rejected. The actual official `requests_7315` snapshot was downloaded and
successfully extracted on the local Windows host. Its previously rejected
`tests/certs/mtls/client/ca` link points to `../../expired/ca/` inside the repository.
This is an environment repair, not a prompt or budget change. Linux/Kaggle
execution of the new variant has not yet been verified.

## Current status: blocked by the supplied API service

Authenticated model discovery succeeds (HTTP 200). Requests using the exact
model ID have returned HTTP 502 (`upstream_error`) and subsequently HTTP 429:
`All available accounts are currently rate-limited. Please retry later.`
No real teacher response or successful tool round trip has been obtained.
The full 29-task cloud run has therefore not been launched.

The private credential dataset is ready and its `isPrivate=true` metadata was
verified. Its local temporary plaintext file was removed after upload. No
plaintext key was found in the variant source or saved output evidence.

Offline validation: all 17 Terra checks and all 11 original EXP009 checks pass;
these tests use mocks, not live teacher completions. They cover unchanged
configuration, Responses round trips, usage capture, incomplete output, tool/time
limits, missing/malformed credentials, internal links, and malicious archive
paths/links/special files. Python compilation also passes.

Evidence is under `../outputs/`: `terra-api-probe*.json`,
`terra-credential-private-check.json`, `terra-snapshot-smoke.json`, and
`terra-preflight.log`. Retry a real tool round trip after provider availability
recovers, then push `terra/kernel` and verify a real cloud teacher response.
