# EXP013: historical V2 + EXP011 LoRA

User-authorized competition scoring submission. Preserve the actual EXP003 V2
archive that scored 0.17 (57504935), and later 0.15 (57634655).

- Historical archive SHA256: `5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`.
- Both root and analyzer use `gemma-4-31b-it-qat-w4a16-ct` with `exp011_easy13`.
- Only changes: one adapter declaration in each agent YAML, plus final EXP011
  adapter_config.json and adapter_model.safetensors. Both prompts, sampling,
  workflow, and evaluation budget are byte-identical to historical V2.
- V2 budgets: 10 minutes, 40 tool calls, 100 turns; command timeout 600 seconds.
- Adapter: EXP011 v1 final output, 13 tasks, 5 epochs, 470 updates, rank8/alpha4.
  SHA256 `1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562`.
- Packaging is CPU-only on Kaggle; no retraining or public-task evaluation.
  Official schema/discovery and archive checks do not establish runtime
  compatibility of the adapter with the quantized scoring backend.

CPU package notebook v1 completed: `laicxm/exp013-v2-31b-exp011-lora`,
kernel ID146014896. Official directory/schema/generation/single-model/adapter
checks passed; all820 tensors are finite. Five local failure-path tests passed.
Archive: 226627427 bytes; unpacked245009408 bytes; nine files with verified CRC
and hashes. SHA256 `6946720ed7b660d0000502672c912055ea95ca804be413ef58c648dbe2fdddd2`.

Submitted2026-11-19 22:56:40 Asia/Shanghai: ref58565784,
scriptVersionId371467151. API accepted; no score in initial response.
`submit.py` validates the cloud manifest and remote source before submitting,
pins notebook version1, and prevents blind retries after an uncertain write.
Submission status and evidence are recorded under outputs/ and EXP_SUMMARY.md.
