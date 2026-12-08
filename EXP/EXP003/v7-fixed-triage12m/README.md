# EXP003 V7 fixed-triage12m

Initially derived from the archived 10-minute V7 candidate on 2026-11-13.
On 2026-11-14 the user supplied a replacement main-agent prompt. Its English
translation now replaces the opening instructions, followed by the original
pre-compaction locator instructions and the unchanged executable command.
Relative to the previous 12-minute package, only `prompts/system.md` changes;
the other six submission files are byte-identical.
The command timeout remains 600 seconds; 40 tool calls and 100 turns remain unchanged.
The 10-minute archive is preserved. The previous 12-minute prompt, ZIP and
validation records are backed up under `outputs/*before-user-rewrite-2026-11-14*`.
See outputs/preflight.json for current checks. The complete Chinese prompt is
`outputs/prompt-zh-user-rewrite-2026-11-14.md`.
The current seven-file ZIP is 7299 bytes, SHA256
`b0bb6dff59c14cbd48136189bd976b5fb3adeb2671f95cf30f5209efe00399cd`.
Source/archive consistency, CRC, deterministic packaging, the cached official
YAML/Agent schema, and six rejected out-of-scope mutations were checked.
The user's historical 'ten minutes' acceptance sentence is preserved literally;
the actual per-task evaluation budget remains twelve minutes.
No model evaluation, Kaggle push or scoring submission was run.
A 12-minute per-task limit does not guarantee the overall evaluation fits its time limit.
