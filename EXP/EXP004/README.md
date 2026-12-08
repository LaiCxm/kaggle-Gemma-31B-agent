# EXP004 - Gemma E2B LoRA pilot

## Objective

Run a small, reproducible supervised fine-tuning experiment to learn the Gemma 4 LoRA workflow and make one E2B submission candidate. This is a process pilot, not a claim that LoRA improves benchmark score.

## Training inputs

- Base checkpoint: google/gemma-4/Transformers/gemma-4-e2b-it-qat-q4_0-unquantized/2 (BF16 QAT training representation; about 10.2 GB).
- Trajectories: adesolanke/gemma4-swe-agent-trajectories, curated OpenHands SWE-rebench traces, CC BY 4.0. The curated corpus has 1,427 trajectories across 814 repositories and excludes encode/httpx. This pilot reads its first 128 trajectories, spanning 118 repositories; these were checked against the competition's four public development repositories with no overlap.
- Renderer: gemma4-swe-kit commit a6276b0878714ed3adcc6da6844341592ebd940b, used to render full multi-turn tool-use traces with loss on assistant turns only.

## Training configuration

- One active L4 training device, 2-hour Kaggle session cap and an 80-minute trainer guard. The verified competition kernel allocates 4 x L4; this minimal pilot uses CUDA device 0 only.
- LoRA rank 16, alpha 32, q/o attention projections on E2B language-model layers 0-34.
- Maximum sequence length 2,048; render the first 128 trajectories (up to 1,024 sampled train windows); 600 optimizer steps; batch size 1 with gradient accumulation 2.
- Validation uses a deterministic instance-ID hash split with a 10% threshold. The current 128-trajectory pilot produces 86 train windows and 5 validation windows; the two instance-ID sets are disjoint. This is a training-loss check, not the competition resolution-rate metric.
- PEFT targets only the language-model q/o projections. Vision/audio modules are excluded explicitly. Kaggle's incompatible optional torchao package is removed in the isolated training kernel; BF16 training does not require it.
- Only supervised next-token positions are projected into the vocabulary during loss computation. CPU tests compare this with full masked cross-entropy and its gradients. Input sequences, labels, and the training objective are unchanged.
- The kernel prints GPU names and memory and rejects GPUs without native BF16 or at least 20 GiB device memory before rendering data. The v6 run received a 14.56 GiB device despite L4 metadata, so model selection metadata alone is not proof of allocated hardware.
- Exports adapter_config.json and adapter_model.safetensors to /kaggle/working/adapter and metrics to /kaggle/working/exp004-metrics.json.

## Acceptance checks

The training kernel must finish at least 100 optimizer updates, report finite validation loss, export non-empty PEFT files, show a non-zero adapter logit delta, and pass g4kit-check-peft against the E2B model config. Before a scoring submission, copy the two adapter files into submission/adapters/e2b_swe_lora/, audit the archive size and paths, and run the official package validator or one public-task harness smoke test.

The Kaggle training kernel consumes GPU quota. Competition scoring uses Kaggle's separate scorer allocation. No score is recorded until an official submission returns a non-null score without an error.

## Observed training result - 2026-10-28

Kernel `laicxm/exp004-gemma-e2b-lora-pilot` v7 completed all 600 steps. Initial/final validation loss was 2.094126 / 1.283671 on five held-out windows; the actual v7 train/validation instance-ID sets are disjoint. This small loss check does not measure code-repair success or establish a leaderboard improvement.

- Optimizer training plus final checks: 1,288.6 seconds; full script: 1,658.5 seconds.
- Active GPU: NVIDIA L4; peak allocated tensor memory: 12.641 GiB.
- Trainable parameters: 4,472,832. Export: 140 F32 tensors, all language-layer q/o LoRA factors for layers 0-34. Official-shape PEFT check: zero missing/unexpected/mismatched tensors.
- Adapter: 17,912,152 bytes; SHA256 `b4118d24808dcf8a6c713590f7377d726bc044fe1d66adbe6544026ed92bf9b0`.
- Adapter canary max absolute logit delta: 12.78125. Independent local download inspection found all weights finite, with full layer coverage.
- Evidence: `outputs/kernel-v7/exp004-metrics.json`, `artifact-validation.json`, and `exp004-gemma-e2b-lora-pilot.log`.

CPU packaging kernel `laicxm/exp004-e2b-lora-candidate` v1 is COMPLETE. The actual six-file adapter submission passed official directory, YAML/schema, generation constraints, adapter discovery/rank, and single-declared-model checks with adk-submission 0.2.13 and swegemma 0.2.11. The downloaded archive independently passed CRC, exact file list, all per-file hashes, training-artifact identity, template content, and metrics identity checks.

The ready candidate is `submission.zip` (16,548,215 bytes), SHA256 `ca520618b0f449ea397b60628220c61af48d7159d9d0334c1c1f3cde4f662380`. The two real adapter files are also copied into `submission/adapters/e2b_swe_lora/`. Evidence: `outputs/package-v1/package-validation.json` and `outputs/package-v1/local-validation.json`.

One initial CLI download saved a 502 HTML error response as `package-validation.json` despite reporting success. JSON parsing caught it; a targeted `kernels output --force --file-pattern '^package-validation\.json$'` retry retrieved the correct report. The failed response is preserved as `outputs/package-v1/package-validation-download-error.html`. Always verify downloaded contents and hashes, not just the CLI exit code.

No full agent compilation, E2B inference on public code-repair tasks, or competition scoring submission has been run for EXP004. A lower validation loss and valid adapter package establish this training/export workflow, not a leaderboard gain.

## CPU preflight

Run `python EXP/EXP004/test_train_lora.py` from the project root. It checks empty/overlength/no-label examples, train/validation separation, reproduces the old visual-layer targeting error on a tiny model, and verifies language-only LoRA backpropagation, PEFT key/shape validation, non-zero logit changes, and exact save/reload behavior. It does not validate E2B GPU memory use or benchmark quality.

Run `python EXP/EXP004/test_package_candidate.py` for packaging preflight. Four tests cover template identity, six-file materialization, missing/ambiguous training outputs, wrong models/ranks/targets, non-finite metrics, a zero-effect adapter, truncated/oversized headers, and visual-tower tensors. These CPU tests stop before dependency installation; the actual official validation must still run on the completed training artifact.

## Launch and logs

First run `kaggle kernels push -p EXP/EXP004/dependencies --timeout 1800` and wait for `laicxm/exp004-e2b-lora-offline-dependencies` to finish. It prepares the same pinned packages and their non-PyTorch dependencies in the official Linux image, without GPU use. Its verified v1 export contains 33 wheels (45,466,766 bytes) for Python 3.12.13.

Then use `kaggle kernels push -p EXP/EXP004/kernel --accelerator NvidiaL4 --timeout 7200`. The training kernel must have internet disabled, the competition attached, and the dependency kernel listed in `kernel_sources`. The API rejected L4 + competition + internet with `Internet cannot be enabled for this competition with the current accelerator.` The v7 offline configuration has been verified at runtime to provide 4 x NVIDIA L4 with 23,034 MiB each. Do not infer hardware from metadata alone. The explicit timeout flag is necessary because the CLI push implementation does not read `session_timeout_seconds` from metadata.

For live logs on Windows, set `PYTHONIOENCODING=utf-8` before `kaggle kernels logs laicxm/exp004-gemma-e2b-lora-pilot --follow`. Plain `logs` only retrieves persisted output. Use the unversioned slug for `kernels pull`; verify the normalized source against the frozen local version.

Once training completes and the adapter and metrics are downloaded and checked, run `kaggle kernels push -p EXP/EXP004/package --timeout 900`. This CPU-only kernel attaches the completed training output and the official wheelhouse, validates the actual adapter with the official directory/schema/generation/discovery checks, and exports `submission.zip` and `package-validation.json`. It does not submit to the competition or run full model inference. Pull and independently verify the ZIP CRC, exact file list, and file hashes before marking the candidate ready.
