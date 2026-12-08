# EXP005: Qwen teacher trajectories on the public tasks

This experiment uses a SiliconFlow OpenAI-compatible API as the teacher model and the public Gemma competition data as the environment. It is a data-generation experiment, not a competition submission.

## Current configuration

- API model placeholder: `Qwen/Qwen3.8-27B`
- API base URL placeholder: `https://api.siliconflow.cn/v1`
- Notebook data source: `gemma-4-developer-agent`
- API key: Kaggle Secret `SILICONFLOW_API_KEY`; never store it in source or output
- Full-run entry point: `run_exp005.py` requests all 129 tasks and resumes from `/kaggle/working/exp005/trajectories.raw.jsonl`
- Current smoke run: the Kaggle entry point is capped at the first 10 tasks to measure API cost and trajectory yield before a larger run.
- Cross-run resume: attach a prior kernel output as a Dataset; the kernel auto-discovers a unique mounted `trajectories.raw.jsonl`, or use `--checkpoint-input <directory>` / `EXP005_CHECKPOINT_INPUT`.
- Full run target: all 129 public task records, covering four repositories
- Runtime guardrails aligned with the successful EXP003 v2 policy: 10 minutes (600 seconds) per task, 40 tool calls per task, 100 turns, and 16,384 output tokens; the API request timeout remains 90 seconds. Non-fatal task timeouts are recorded and skipped, while balance/quota errors stop the batch.

The notebook does not expose `patch` or `test_patch` to the teacher. The teacher sees the problem statement, hints, repository snapshot, and the declared code tools. The reference test patch is reserved for a later verification stage.

## Data flow

1. Discover the mounted competition directory and validate `tasks.jsonl`.
2. Extract one task snapshot into an isolated workspace.
3. Let the API model perform the EXP003 v2 triage workflow itself: screen obvious HARD tasks, complete a mandatory read-only code-analysis phase equivalent to the former analyzer, decide EASY/HARD, and only then edit/test accepted tasks using `read_file`, `run_command`, `edit_file`, `write_file`, `search_code`, `get_status`, and `submit_patch`.
4. Save the complete tool-use trajectory and generated diff to JSONL.
5. Run the official public-task verifier in a separate stage and mark only verified trajectories as training candidates.
6. Render verified trajectories into the target model's chat and tool format before SFT. Qwen messages must not be copied directly into Gemma 4 E2B training without conversion.

## API check

The public SiliconFlow catalog currently exposes `Qwen3.8-2.4T-A95B` and `Qwen3.6-27B` with tools marked as supported, but it does not expose a public entry for the exact `Qwen/Qwen3.8-27B` identifier. The account-scoped endpoint was tested directly on 2026-10-28 and returned a native tool call for the exact model.

The exact probe result was `finish_reason: "tool_calls"`, function name `emit_probe`, arguments `{"marker":"native-tools-ok"}`, and `native_tool_calls_supported: true`. The kernel retains the forced probe for regression checks; run it with `--probe-tools`. The key was supplied transiently and was not written to source, metadata, logs, or output files. The notebook should continue reading it from the Kaggle Secret `SILICONFLOW_API_KEY`.

## Launch

The kernel is intentionally CPU-only because the model is called remotely. Use the kernel's internet setting, attach the competition data, and create the Kaggle Secret `SILICONFLOW_API_KEY`. `run_exp005.py` starts the full resumable run. A stopped run writes `run_state.json` and appends each task record with an `fsync`; rerunning with the same checkpoint directory skips only records whose `task_status` is `completed`. For a new Kaggle kernel version, attach the previous output as a Dataset so the checkpoint can be restored into writable `/kaggle/working`. No trajectory is marked resolved by this skeleton; official verification is required before SFT.
