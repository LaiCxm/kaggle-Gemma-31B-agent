# EXP003 V2 + Budget-Fit budgets, 12 minutes

- Baseline: immutable `../outputs/submission-57634655/submission.zip`, the byte-identical V2 archive scored 0.17 and 0.15.
- Preserve root preliminary HARD screen, one read-only analyzer, root evidence verification and conservative EASY/HARD screen; preserve both 31B model declarations, tools, prompts, and analyzer sampling.
- Change only `eval_config.yaml` (12 minutes, 28 tool calls, 240-second command timeout, 80 turns) and `configs/sampling.yaml` (8192 output tokens).
- Root thinking remains 4096; analyzer output/thinking remains 4096/1024. Both retain temperature 0.2 and top_p 0.95.
- The prompt's existing "within ten minutes" sentence is an acceptance caution, not the execution timeout. It is intentionally unchanged to isolate the budget experiment.
- Reference: cached Budget-Fit single-agent source, documented in `docs/Idea_Research/weekly-2026-10-12.md`. Its 8-minute timeout is replaced by the user-requested 12 minutes; its prompt and single-agent structure are not copied.
- Validation: `python EXP/EXP003/v2-budgetfit12m/verify_package.py`; report at `outputs/preflight.json`. This verifies packaging/configuration, not model success or total hidden-evaluation runtime.
- New private CPU packager: `laicxm/exp003-v2-budgetfit-12m`. Kaggle submission state/evidence is recorded under `outputs/` and in `EXP/EXP_SUMMARY.md`.
- Risks: the 28-call limit can end a task before 12 minutes, and screening does not guarantee the overall 12-hour limit. Previous V3 12-minute failure used a different workflow and looser non-time budgets; it is not this experiment.

## Execution result, 2026-11-01

- CPU kernel V1 (ID 142128286) completed. The downloaded ZIP contains exactly the seven intended files and passed CRC; remote source equals local source.
- Cloud ZIP SHA256: `029b9a919139c18a88a6f5014fc81031f0c405fc90aa73d6cb770cd59f04e153` (3722 bytes). Local ZIP differs only in Windows/Linux ZIP `create_system` metadata; normalization reproduces the cloud ZIP exactly. Uncompressed file bytes are identical.
- One `create_code_submission` attempt at 22:44 Asia/Shanghai was rejected with HTTP 400 / FAILED_PRECONDITION: `Submission not allowed:  Your team already has 1 pending submissions; please wait for one to finish scoring.`
- Existing submission `57843709` remains PENDING; no new submission was created or existing job cancelled. This is a submission precondition blocker, not a model evaluation failure or score zero. Evidence: `outputs/submission-attempt.json`.
- Once the pending limit clears, submit the already verified kernel `laicxm/exp003-v2-budgetfit-12m`, version **1**, output `submission.zip`; there is no need to rebuild or change configuration.
- Adversarial review checked wrong-baseline/prompt drift, missing include/file, absolute/traversal paths, incorrect budgets, source embedding, ZIP CRC and remote bytes. All tested checks passed; no public-task model inference or hidden evaluation ran for this variant.

## Submission accepted, 2026-11-02

- Existing submission `57843709` finished with score 0.17 and no error, clearing the pending limit. Its package was not re-audited in this operation.
- Submitted the unchanged, verified kernel V1 at **08:00:15 Asia/Shanghai**. API returned reference **57887168**; the submissions list independently confirms **PENDING** with the intended experiment description. No score is available yet.
- Source, prompts, models, budgets and cloud ZIP are unchanged from November 1. Preflight was rerun successfully before submission.
- Evidence: `outputs/submission-attempt-2026-11-02.json`. The prior rejected attempt remains available separately.
