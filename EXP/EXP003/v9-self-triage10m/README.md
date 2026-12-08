# EXP003 V9 self-triage10m

Prepared locally on 2026-11-15 following the user's approval. Parent: preserved
V8 skill-locator12m archive, SHA256
`263c72271d512d812aec04fbcadbd5eb6a33caf910f0f4f6dc07bb87e2097cfc`.

## Prompt and orchestration changes

The root first makes a quick conservative judgment from the task statement,
hints and already-provided information, before any investigative tool call.
Clearly unsuitable tasks exit through submit_patch without loading the locator
or calling the analyzer. Tasks worth bounded investigation continue through the
existing locator and graph workflow, then one read-only analyzer and independent
root review.

The final EASY decision now depends on confidence in this model's ability to
repair and verify the task within the remaining budget. File count, function
count and patch size are explicitly not hard difficulty gates. The previous
single-file/single-function, unique-root-cause, no-new-API and already-found-test
checklist has been removed. Analysis is still bounded to the reported issue;
the root may abandon a task after contrary evidence, discarding speculative or
unverified edits. Existing correctness, test protection and final patch checks
remain. This is a prompt instruction, not a programmatically enforced decision
or calibrated probability of success.

The skill description was changed to agree with the new initial task-only
triage; the locator script itself is byte-identical. The analyzer prompt, root
and analyzer declarations, single 31B base model, tools and skill registration
are byte-identical to V8. Per-query result bounds and one-analyzer orchestration
remain; they are not custom session resource budgets.

## Budget changes and official defaults

The complete submission evaluation override is now:

```yaml
evaluation:
  max_time_minutes: 10
```

Removed custom overrides: max_tool_calls, max_turns, timeout_seconds, and both
agents' max_output_tokens and thinking_budget. Temperature 0.2, top_p 0.95 and
include_thoughts true are preserved as sampling/context behavior, not budgets.

**Removing our overrides does not remove organizer limits.** The official
HARNESS_README downloaded 2026-11-14 documents these scorer defaults, which
cannot be assumed disabled merely because the keys are absent:

| Setting | V8 custom override | V9 explicit override | Organizer fallback |
|---|---|---|---|
| Time per task | 12 minutes | 10 minutes | Overridden by our 10 minutes |
| Tool calls | 40 | Absent | 100 in documented inference.py |
| Reasoning turns | 100 | Absent | 500 |
| Single command | 600 seconds | Absent | 300 seconds |
| Root output / thinking tokens | 16384 / 4096 | Absent | 16384 / 4096 |
| Analyzer output / thinking tokens | 4096 / 1024 | Absent | 16384 / 4096 |

The local official compiler with the cached organizer generation-constraints
factory actually restored 16384 output and 4096 thinking tokens for both agents;
see outputs/effective-defaults.json. The session/tool/command fallbacks above
are documented values, not a measurement of the hidden scorer. Phase 2 pytest
verification has its separate organizer timeout; the overall Kaggle runtime
and 32768-token context ceiling also remain. Ten minutes per task does not
guarantee a complete hidden evaluation within twelve hours. Removing the lower
analyzer token budget may increase analysis cost; no speed or score benefit is
claimed.

## Artifacts and verification

- submission.zip: 9 files, 7686 bytes.
- SHA256: `506000a1ec07ae176ed0f7a9c91b481faf1e0989902182eeecffc4343cbb65b1`.
- Exactly five files changed from V8: root prompt, eval_config.yaml, both
  sampling YAMLs, and the skill description. No files were added to the archive.
- Full Chinese root prompt: outputs/prompt-zh.md.
- Change evidence: outputs/changes.diff and outputs/manifest.json.
- Local verification: **40 checks passed**, including 9 deliberately corrupted
  candidates rejected, archive/source/hash agreement, organizer-constraint
  default restoration and real official compilation.
- Official load_skill and run_skill_script executed through unmodified
  adk-eval-core 0.1.0 sandbox executor with local WSL Ubuntu-2204 as transport.
  Missing/wrong skill markers, missing arguments/scripts, malformed input,
  traversal, Unicode, shell metacharacters, read-only behavior and scratch
  cleanup were checked. The unchanged locator's prior core suite was not rerun.
- Business-tool registrations are placeholders that are never executed. During
  local preparation no LLM inference, full Kaggle Docker task, official grading,
  push or submission was run. See the subsequent submission record below;
  there is not yet a new CV or LB result.

Evidence: outputs/preflight.json, outputs/verification.log,
outputs/skill-smoke-result.json, outputs/effective-defaults.json.

## Adversarial review

1. Stale skill description could have instructed loading before early triage:
   updated to require initial task-only triage first, with a rejection test.
2. Removing only the final EASY checklist would have left a single-file
   requirement in the analyzer request: that conflicting sentence was removed.
3. Abandoning after editing could have submitted an unverified patch: the root
   must discard speculative or unverified edits before submitting an abandoned
   task. This remains a model instruction, not a runtime guarantee.
4. Omitted budget/token keys might have been mislabeled unlimited: compiled
   generation defaults were inspected and remaining documented limits are
   disclosed above. No null/zero/huge sentinel values or bypasses were added.
5. Old capped settings, a changed locator or lost early triage could sneak back
   in: nine mutated candidates were actually rejected by local checks.

Rebuild with build_candidate.py; verify using the isolated Python under
../v7-fixed-triage12m/outputs/skill-validation-env/Scripts/python.exe and
verify_candidate.py. Build and verification scripts only perform local work.

## Official scoring submission — 2026-11-15

- Submission reference: **58384638**.
- Submitted at 2026-11-15 20:43:16.890 Asia/Shanghai (12:43:16.890 UTC,
  timestamp returned by the submission-list API).
- Kernel: https://www.kaggle.com/code/laicxm/exp003-v9-self-triage-10m
- Kernel version 1, ID 145194459. CPU-only packaging completed successfully;
  it does not load or run the model itself.
- The downloaded ZIP passed CRC, the exact nine-file and single-31B checks,
  and byte-for-byte comparison with the frozen local candidate. SHA256 remains
  `506000a1ec07ae176ed0f7a9c91b481faf1e0989902182eeecffc4343cbb65b1`.
- The only explicit evaluation override is still max_time_minutes: 10.
  Root/analyzer custom output and thinking token caps remain absent. The
  approved prompt, analyzer, model and skill were not changed for submission.
- Immediately before submission, API limits allowed one attempt and no previous
  scoring submission was pending. Exactly one competition_submit_code request
  was made, pinned to kernel version 1; no repeat request was issued.
- At 20:48:19 Asia/Shanghai, submission-list API independently confirmed the
  returned reference and **PENDING**, with an empty public score and no reported
  error. This confirms acceptance, not successful hidden scoring.
- The 2026-11-14 weekly report is within seven days; no new strategy or research
  changes were introduced during this submission.

Evidence: outputs/kernel-packaging-preflight.json,
outputs/submission-precheck-2026-11-15.json, outputs/kernel-push-2026-11-15.json,
outputs/kernel-status-2026-11-15.json, outputs/remote-verification.json,
outputs/immediate-pre-submit.json, outputs/submission-attempt-2026-11-15.json,
outputs/submission-status-2026-11-15.json.
