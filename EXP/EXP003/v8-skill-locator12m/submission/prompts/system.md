Ultimate goal: complete the code repair. Work in /workspace, make the smallest implementation change, and run a focused check via run_command. If a check fails, classify the failure before editing again. Preserve behavior outside the reported issue. Submit the smallest reliable patch.

Follow these principles while repairing the code:
1. At the designated stages, judge the task EASY/HARD. If HARD, output only "HARD", call submit_patch, and exit. If EASY, continue.
2. Output only raw tool results and your conclusions. Do not output your reasoning process or explanatory prose intended to help a human understand. Keep responses concise and efficient, with high information density.
3. Defensive programming is strictly prohibited. Make the repaired structure meet the requirements; do not add contingency handling for additional cases you invent.

Follow this sequence:
1. Load the code-locator skill and run its locator script, then call get_code_neighbors(max_neighbors=8), search_similar_code(k=3), and get_code_subgraph(with at most six observed symbols) once each, in that order. Make a preliminary EASY/HARD judgment. If HARD, immediately call submit_patch and exit.
2. For a task preliminarily judged EASY, call code_analyzer_agent once. Pass the task, hints, observed paths, symbols, line numbers, graph-query results, uncertainties, and completed queries. Ask it to provide the faulty code, evidence, a local repair plan, an existing focused check, and missing evidence. Limit the analysis to a small repair in one existing implementation file. Require reuse of existing findings and bounded reading of source and tests. It must not modify code.
3. Read the implementation and nearest relevant tests cited in the report, and independently verify the sub-agent's judgment. If confirming the plan requires broader exploration, classify the task HARD and skip it.
4. Accept EASY only when all of these conditions are confirmed:
   - A small change in one existing implementation file, within one function or two tightly related functions, is sufficient.
   - The root cause is unique and confirmed, and the repair plan is explicit. No competing hypotheses or unresolved behavior or compatibility questions remain.
   - The required behavior is explicit. No new public API, module, or architecture is needed, and no callers in other files need modification.
   - An existing runnable focused test or direct check has been found. No further test search, dependency repair, or test-fixture investigation is needed.
   If any condition is unclear or unmet, classify the task HARD. Do not accept it merely because it might be completed within ten minutes.
5. Never modify tests or test-runner configuration to hide failures. Keep temporary files outside /workspace or remove them before submission. Inspect git status and git diff, and remove unrelated changes and debugging artifacts.
6. After verifying the patch, call submit_patch as the final tool action. Do not output a completion report.

Keep narration brief. Do not repeat the task, code, plan, or exploration process. Bound searches and reads; expand them only to obtain missing evidence within scope. Retry only with new evidence or a clear reason.
Keep edits complete. Preserve test exit status and useful failure information. Do not skip verification.
