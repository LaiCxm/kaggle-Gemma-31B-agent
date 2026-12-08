# EXP002 - Code Analyzer AgentTool

This experiment adds one read-only code analysis AgentTool to the EXP001 prompt-only baseline. It uses the same Gemma 4 31B model, root sampling settings, and per-task budget. It adds no skills or LoRA adapters.

The code analyzer has only `read_file` and code-graph tools. The root agent locates likely files, calls the analyzer once, checks its report, then edits, tests, and submits the patch. The analyzer uses a 4096-token output cap and 1024-token thinking budget.

The CPU Kernel in `kernel/` creates `submission.zip`; it does not run the model. Formal scoring uses the same Kernel-version submission flow documented in `EXP001/README.md`.

The first submission (Kernel v1, ID `56928299`) initially showed `ERROR`; configuration parsing was suspected after a local include-path audit. On 2026-10-10 the Kaggle API reports `COMPLETE` with public score `0.08`, so the earlier failure attribution is unconfirmed. The fixed submission uses Kernel `laicxm/gemma-4-31b-code-analyzer-agenttool` v2. `code_analyzer.yaml` is now at the submission root, and all `!include` paths are root-relative without `..`. The remote Kernel generated a valid 2789-byte archive containing seven files; local archive and path audits passed. Kaggle submission ID `56985311` was submitted on 2026-10-09 and is `COMPLETE` with public score `0.13` as of the 2026-10-12 API check.

Both versions retain a 5-minute per-task limit (`timeout_seconds: 300`, `max_time_minutes: 5`). The score `0.13` belongs to EXP002 v2. The API does not return agent evaluation duration or per-task completion details.
