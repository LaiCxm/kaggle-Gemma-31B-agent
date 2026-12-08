# EXP003 V5: root screening, direct solving, 12 minutes

Baseline: submission **57887168**, kernel `laicxm/exp003-v2-budgetfit-12m` V1. Its immutable cloud ZIP SHA256 is `029b9a919139c18a88a6f5014fc81031f0c405fc90aa73d6cb770cd59f04e153`.

## Requested change

- Remove the analyzer tool, `code_analyzer.yaml`, its prompt and its sampling configuration.
- The root agent screens obvious HARD issues, then proceeds directly to implementation, relevant tests and patch submission. It no longer delegates, waits for a report or performs a separate report-based second triage phase.
- Preserve the conservative local-repair criteria, test protections, scope-expansion exit, diff inspection and final `submit_patch` instructions. The inherited "within ten minutes" sentence remains a caution against accepting uncertain work, not a runtime limit.
- Preserve the base model `gemma-4-31b-it-qat-w4a16-ct`, all nine root tools and sampling: temperature 0.2, top_p 0.95, output 8192, thinking 4096, include_thoughts true.
- `eval_config.yaml` is byte-identical to the latest submission: **12 minutes**, **28 calls**, **240-second command timeout**, **80 turns**. That baseline already used 12 minutes.
- No skills, LoRA, new dependencies or public-task model runs are introduced.

## Validation and risk

Run `python EXP/EXP003/v5-single-agent12m/verify_package.py`. It checks immutable baseline identity, allowed changes, includes/paths, tool/model identity, prompt flow and safety constraints, embedded source, deterministic ZIP/CRC and ten malformed/drift cases. Evidence is under `outputs/`.

Only `agent.yaml` and `prompts/system.md` change; the three analyzer files disappear; the root sampling and evaluation budget remain byte-identical. ZIP host metadata is fixed to Unix for equal Windows/Linux hashes.

The previous multi-agent 12-minute submission exceeded the overall scoring runtime. Removing delegation does not guarantee a faster full run: the root may accept more tasks or spend longer on its own code exploration. This experiment removes delegation and report-dependent re-screening together, as requested; it is not an isolated causal estimate of delegation alone. No model success rate is claimed from packaging checks.

New private CPU kernel: `laicxm/exp003-v5-single-agent-12m`.

## Submission, 2026-11-03

- CPU packager V1 (ID 142524265) completed. Its downloaded source and four-file ZIP match local artifacts exactly; CRC passed. ZIP: 2336 bytes, SHA256 `80ab43f434f82d6d38a4c731a13b629eacedc5965eb421ef3f2c0f7b00f7a768`.
- Submitted at **21:37:36 Asia/Shanghai**. The API returned reference **57949541**, independently confirmed **PENDING** in the submissions list, with no score yet.
- Submission evidence: `outputs/submission-attempt-2026-11-03.json`; cloud evidence: `outputs/remote-verification.json`.
- Adversarial review rejected missing files/includes, absolute/traversal paths, retained analyzer files/references, altered time/output budgets and prompt drift. No hidden model evaluation was locally reproduced.
