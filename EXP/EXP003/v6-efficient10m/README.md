# EXP003 V6 — V2 efficiency prompts, 10 minutes

Prepared locally on 2026-11-13 after user approval. No Kaggle push, model evaluation or competition submission has been performed.

## Baseline and scope

The baseline is the immutable V2 archive `../outputs/submission-57634655/submission.zip`, recorded as the same package used for the historical 0.17/0.15 results. Its SHA256 is `5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c`.

Only these two files differ inside the seven-file submission:

- `submission/prompts/system.md`
- `submission/prompts/code_analyzer.md`

Both retain their original V2 bytes as a prefix and add the approved efficiency rules. The analyzer addition explicitly requests one report using five fields, so it does not request a second report alongside the original instructions.

The five YAML files are byte-identical to V2. This candidate does not use the analyzer-first working directory, the V5 single-agent workflow, or the separate 12-minute Budget-Fit configuration.

## Preserved configuration

| Setting | Value |
|---|---|
| Root and analyzer model | `gemma-4-31b-it-qat-w4a16-ct` |
| Workflow | Root preliminary HARD screen → one read-only analyzer → root evidence verification and EASY/HARD decision → repair, test, submit |
| Per-task wall-clock budget | 10 minutes |
| Maximum tool calls | 40 |
| Maximum turns | 100 |
| Single-command configured timeout | 600 seconds |
| Root maximum output / thinking budget | 16384 / 4096 tokens |
| Analyzer maximum output / thinking budget | 4096 / 1024 tokens |
| Temperature / top_p, both agents | 0.2 / 0.95 |
| Root tools | Nine original tools plus the original analyzer AgentTool |
| Analyzer tools | `read_file` and the three original code-graph tools |
| AgentTool setting | `skip_summarization: true` |
| Skills / LoRA | None |

Generation limits above are response-generation settings, not a newly added total-token allowance for the task.

## Prompt changes

- Keep narration brief and act when the next step is clear.
- Search and read bounded ranges; expand for missing evidence or truncated output.
- Pass existing discoveries to the analyzer and avoid repeating repository discovery.
- Retry an unproductive action only with new evidence or a concrete reason.
- Keep edit arguments complete, retain test exit status and useful failures, and preserve verification.
- Ask the analyzer for one concise report: Location, Evidence, Local change, Verification target, Unknowns. Preserve uncertainty and compatibility risks.

No new screening threshold, fixed exploration-call count, periodic summary, status-polling schedule, tool, callback, or runtime controller was added.

## Artifacts and verification

- Local package: `submission.zip` — 4377 bytes, seven files.
- Package SHA256: `7cdffc07be69102c51db3ef397fe071679e98f44e0cb00fdf1272da8c7c165e5`.
- Exact changes: `outputs/changes.diff`.
- Verification evidence: `outputs/preflight.json`.
- Chinese research and approved draft: `../../../docs/Idea_Research/local-agent-efficiency-2026-11-13.md`.

The cached official sandboxed YAML loader and agent schemas accepted both agent configs. ZIP CRC, file set, include references, unchanged config bytes, original prompt preservation and deterministic packaging passed. Seventeen malformed or out-of-scope package cases were rejected, including missing/empty files, invalid YAML, bad includes, path traversal, budget/model drift, prompt drift, duplicate ZIP members and damaged archives.

These are static package/schema checks. Full ADK compilation, model inference, official verifier execution and leaderboard scoring were not run. The added instructions increase prompt input length; any reduction in generated tokens or wall-clock time remains unmeasured. This candidate does not guarantee the overall 12-hour runtime limit.
