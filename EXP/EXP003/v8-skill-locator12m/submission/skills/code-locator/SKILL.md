---
name: code-locator
description: Run the read-only repository locator required by workflow step 1 before graph queries and EASY/HARD triage.
---
Run once with run_skill_script, skill_name="code-locator", file_path="scripts/locate_code.py".
Pass args as an object with one key, anchors: a JSON string containing [paths, symbols, terms].
Use at most six exact task anchors per array and at least one overall: relative paths, dotted symbols, or distinctive literal/error terms. JSON-escape quotes and newlines.
Example args: {"anchors":"[[\"pkg/client.py\"],[\"Client.send\"],[\"DecodeError\"]]"}.
The script scans /workspace and returns bounded JSON with paths, lines, symbols and test candidates. It never edits files or decides EASY/HARD. no_match/unavailable/partial means incomplete evidence, not HARD by itself. Use returned observed symbols for the main workflow's graph queries.
