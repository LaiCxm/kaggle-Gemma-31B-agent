# EXP006 - Qwen-only External A+B LoRA on E4B

This kernel is the first executable run of the reviewed Qwen-only plan in
`docs/QWEN_LORA_PLAN.md`. It trains a full language-module LoRA adapter for
the E4B training checkpoint using Kit External A and one accepted attempt per
issue from External B. External B2, native Gemma traces, and unresolved traces
are excluded.

The CPU preparation kernel streams the large JSONL files from the mounted Kit dataset. It
filters `encode/httpx`, competition-repository overlap, privacy-redacted
records, non-Qwen records, incomplete tool traces, and per-step contexts over
16,384 tokens. Repository hashes reserve 15% for validation and 15% for a
held-out report; all attempts for a task remain in one split. It re-renders
assistant turns with the actual E4B tokenizer/template and exports a hashed
token corpus, row index and READY report. The GPU kernel verifies these
fingerprints before loading the model.

The GPU run uses explicit four-device BF16 model parallelism, SDPA and gradient
checkpointing. It checks the longest retained sequence with forward/backward,
evaluates a fixed hash-selected 64-step validation probe, and attempts one full
shuffled pass over every retained training step. The validation loss is not
the official task-resolution metric. All existing language-layer q/k/v/o and
gate/up/down projections are targeted; vision/audio remain frozen.

Checkpoints include adapter, optimizer, cursor and RNG state. At 10.5 hours the
run saves PARTIAL_TIME_GUARD, rather than claiming completion. To continue, mount
that completed kernel's output into a subsequent run; exactly one trainer.pt
must exist. Resume rejects mismatched training recipes or corpus fingerprints.

## Execution and evidence

1. CPU: `kaggle kernels push -p EXP/EXP006/prepare --timeout 14400`.
2. Require COMPLETE and `exp006-prepared/report.json` with status READY.
3. GPU: `kaggle kernels push -p EXP/EXP006/kernel --accelerator NvidiaL4 --timeout 43200`.
4. Require live hardware, GPU_PREFLIGHT_PASS and a TRAIN update before calling
   the training launch verified. QUEUED alone is insufficient.

Local checks: `python EXP/EXP006/test_train_lora.py`. Actual source-record/schema
checks and a tiny-model backward/export/reload/resume probe pass; they do not
prove real 16k E4B GPU execution. Logs are in outputs/preflight-resume.log.
The published external resolved labels have not been regraded.

This is a training kernel, not a competition submission. A finite loss and a
nonzero adapter effect do not establish a leaderboard gain. The adapter must
pass the official package checker and the E4B harness comparison before any
scoring submission.
