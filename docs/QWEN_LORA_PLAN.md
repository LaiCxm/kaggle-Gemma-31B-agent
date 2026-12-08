# Qwen-only LoRA plan

Status (2026-10-30): Q1 training authorized. CPU preparation is READY. GPU R2 v8 completed 372 optimizer updates on four L4s and stopped at the 10.5-hour time guard with a valid resumable checkpoint: cursor 1,488/8,720 (17.06%), initial validation loss 0.530670, last training loss 0.329523. The adapter has 516 finite tensors and the trainer state is present. This is partial training, not a complete epoch; final validation, public-task evaluation and competition scoring have not been run. Source success labels have not been re-executed; this limitation remains explicit.

## 1. Scope

The teacher-data scope is limited to the Kit dataset's Qwen trajectories:

- `external_A`: 14 trajectories, 14 issues, 14 repositories, 382 assistant steps.
- `external_B`: 729 first accepted attempts, 729 issues, 487 repositories, 25,165 steps.
- `external_B2`: 824 additional attempts on 473 of the B issues, 29,389 steps. The attempt ranks are 2 for 473 rows and 3 for 351 rows.

All three external tiers identify `Qwen/Qwen3-Coder-480B-A35B-Instruct` as the generating model. Native Gemma trajectories and native unresolved attempts are excluded. The ADE corpus is not added: it is another conversion of the same Nebius OpenHands/Qwen lineage and would duplicate source tasks and trajectories.

The competition's 129 public tasks are evaluation material, not positive training data. The Kit validation report finds 5 B and 6 B2 trajectories from `encode/httpx`; all 11 are excluded because that repository is one of the competition repositories. No other exact competition repository appears in the Kit index, but the public task identity and problem-statement exclusion checks remain mandatory.

## 2. What Kit gives us and what it does not prove

Kit has already converted the OpenHands calls to the nine competition tools, rendered them with the Gemma template, checked token boundaries, and deduplicated exact action sequences. This makes it a usable starting point and avoids rebuilding a converter.

It does not establish that every external success is a correct patch. The published validation says that external `resolved` labels were not regraded and source tool outputs were not re-executed. In B, 6,285 editor observations were retained from the source and 4,531 were reconstructed from cached files; in B2, 7,071 were retained and 5,513 reconstructed. Therefore the records are positive teacher demonstrations with a provenance limitation, not oracle labels.

The index also shows long episodes: B has 13,110 steps with per-step context at most 16,384 tokens, and B2 has 15,440. A whole episode's maximum context is at most 16,384 for only 21 B and 18 B2 trajectories. The training loader must therefore filter individual steps, and must not claim that the complete episodes fit a shorter window.

## 3. Dataset construction

The first trainable corpus is `A + B-first`, with one attempt per canonical `(repository, issue)`:

1. Require the exact Qwen generating-model identifier, `source_resolved_label=true`, valid native tool arguments, a final `submit_patch`, finite token IDs, and a supported repository licence.
2. Exclude the 11 `encode/httpx` rows, any public competition identity or matching problem statement, and any duplicate action-sequence hash.
3. Exclude rows with privacy redactions in the primary run. Keep a separately labelled redaction-inclusive ablation; do not silently mix altered text into the main result.
4. Keep only supervised steps whose complete prefix plus target is at most 16,384 tokens. Do not split a target in the middle and do not train on tool-result tokens.
5. Split by canonical repository using a fixed hash. All attempts for an issue and all issues in a repository stay in one split. Reserve 15% of repositories for validation and 15% for a final held-out external check; never split individual trajectories at random.
6. Treat B2 as a correlated-attempt ablation. In that ablation, sample issues uniformly and select at most one B/B2 attempt per issue per epoch. Rotate the selected attempt between epochs; B2 must never increase an issue's weight.

The main mixture is therefore not “all 1,567 rows shuffled together.” The primary comparison is:

- `Q0`: no adapter, the unmodified E4B agent;
- `Q1`: Qwen `A + B-first`, one attempt per issue;
- `Q2`: the same token/update budget with issue-balanced B/B2 rotation;
- `Q3`: Q2 plus the redaction-inclusive ablation.

The external corpus is large enough that equal trajectory counts would not be a fair comparison: B2 has more turns and longer prefixes. Each comparison uses the same supervised-token budget, update count, seed, context cap and validation split.

## 4. Student and training recipe

The student is `gemma-4-e4b-it-qat-w4a16-ct` for serving. Training cannot attach PEFT directly to the compressed serving package; use a compatible BF16 training copy or a supported NF4 QLoRA copy, then serve the exported adapter on the exact permitted E4B checkpoint.

“Full LoRA” here means all language-model linear projections, not full-parameter fine-tuning:
`q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, and `down_proj`. Vision and audio modules remain frozen and un-targeted.

The first controlled setting is rank 16, dropout 0.05, `alpha=8` (nominal scale 0.5), learning rate `2e-5`, gradient checkpointing, microbatch 1, and a 16,384-token cap. A preflight must verify memory and finite gradients. If 16k cannot fit, run a separately named 8k experiment; do not silently truncate the 16k corpus. Before selecting the final adapter, compare fixed-scale alternatives `alpha=4`, `8`, and `16`; avoid interpreting rank-16/alpha-32 as a safe default because a public report observed repeated commands and zero score at scale 2.0.

The loss is next-token cross-entropy on assistant completions only, including tool calls and available assistant reasoning. User messages, tool declarations, and tool observations are prefix context with label `-100`. Use Kit's saved native target IDs where provided; for external rows tokenize prefix and completion separately and never jointly retokenize the boundary.

## 5. Evaluation gates

Loss is only a pipeline check. An adapter is eligible for a competition smoke test only if all of these pass:

- CPU corpus/schema/tokenizer/mask checks and no train/validation repository overlap;
- finite training and validation loss, nonzero adapter effect, exact E4B target-module coverage, and save/reload parity;
- the same official harness, prompt, sampling, time budget and seeds run on the unmodified E4B model and the adapter;
- public-task outcomes recorded for all 129 tasks, with the 114 sound tasks reported separately using the empty-patch/reference-patch control from the local evaluation data;
- at least three repeated seeds or paired reruns, reporting resolved tasks, patch application, test pass, invalid-tool calls, empty patches, context/time failures, tokens and wall time;
- the 165 verified noncompetition tasks from the local Dmitrii validation set used as development evidence, because repeated runs show several-task variance;
- no conclusion based on validation loss alone. A score gain must survive the paired task comparison and must not be explained by a material timeout increase.

Only after a candidate passes these gates should one official submission be used. Public leaderboard feedback is then treated as a final observation, not another training label.

## 6. Adversarial review and responses

### Teacher labels may be wrong

This is real: Kit does not regrade external patches. The mitigation is to keep the source label explicit, run structural filters, and re-execute a stratified sample of teacher patches against their pinned repositories before the full run. If the sample has a material failure rate, use only the verified subset or stop; never relabel the remainder as correct.

### B2 may leak the answer into validation

It will if rows are split independently. The repository/issue grouping above keeps B, B2 and any repeated attempt on one side. The issue-balanced sampler prevents B2 from multiplying a task's weight.

### Source observations may be stale

The primary run records the retained/reconstructed observation flags and excludes privacy-edited rows. A strict-observation subset is a required diagnostic. If it is too small, that is reported as a data limitation rather than hidden by claiming native execution parity.

### Qwen is much stronger than E4B

The adapter may imitate tool syntax without transferring the teacher's bug-solving ability. The E4B base has a reported 0/31 result in one small local screen, so a no-gain result is plausible. The experiment must therefore compare behavior and task resolution, and must not treat imitation loss as evidence of competence.

### The student checkpoint may not match the serving checkpoint

Training on a dequantized or NF4 copy can produce an adapter that behaves differently on the official W4A16 model. Require logit/effect probes on the official serving route, finite weights, target coverage and one harness smoke task before using any score.

### Full projection coverage can overfit or amplify actions

All-linear LoRA has substantially more trainable parameters than the old E2B q/o pilot. The alpha/r sweep, fixed token budget, held-out repository split and invalid-call/timeout gates are mandatory. A lower loss with repeated commands or more timeouts is a rejection, not a success.

### The second-tier material is not all training data

`dmitri` is local evaluation and timing evidence; `faultlines` is failure-label evidence without task text; `oracle` measures localization/test-information counterfactuals; `zys` contains mixed-model counterfactual outputs. They inform filters and evaluation, but are not merged into the Qwen teacher corpus. This preserves the Qwen-only requirement.

## Decision

Kit should be the primary Qwen teacher source. The safe first run is `Q1`: External A plus one B attempt per issue, competition-overlap and redaction exclusions, issue/repository-held-out validation, 16k step filtering, full language-module LoRA on E4B, and official-harness task evaluation against the unmodified E4B baseline. B2 is valuable, but only as a controlled issue-balanced ablation after Q1; concatenating B and B2 as independent samples would repeat the main failure mode identified in the review.
