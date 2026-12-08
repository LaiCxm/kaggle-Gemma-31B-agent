"""Package the approved skill migration locally; no cloud or model calls."""
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent / 'v7-fixed-triage12m'
OLD = ROOT.parent / 'v7-fixed-triage10m'


def main():
    base_zip = (BASE / 'submission.zip').read_bytes()
    assert hashlib.sha256(base_zip).hexdigest() == 'b0bb6dff59c14cbd48136189bd976b5fb3adeb2671f95cf30f5209efe00399cd'
    with zipfile.ZipFile(BASE / 'submission.zip') as z:
        assert z.testzip() is None
        before = {name: z.read(name) for name in z.namelist()}
    assert all((BASE / 'submission' / name).read_bytes() == data for name, data in before.items())
    files = before.copy()
    prompt = before['prompts/system.md'].decode().split('\nLocator command:', 1)[0].rstrip() + '\n'
    old_step = 'Run the locator via run_command'
    new_step = 'Load the code-locator skill and run its locator script'
    assert prompt.count(old_step) == 1
    files['prompts/system.md'] = prompt.replace(old_step, new_step).encode()
    agent = before['agent.yaml'].decode()
    assert '\nskills:' not in agent
    files['agent.yaml'] = agent.replace('\ngenerate_content_config:', '\nskills:\n  - skills/code-locator\n\ngenerate_content_config:').encode()
    original = (OLD / 'locator.py').read_bytes()
    assert hashlib.sha256(original).hexdigest() == '6f03e0215a9e479af258dc90ce56db702f8353d6c52f440c55dedb2ff51e5690'
    source = original.decode()
    core = source[source.index('SKIP ='):source.index('\ndef main():')]
    # The official executor places its generated wrapper inside /workspace.
    # Exclude that wrapper so embedded task anchors cannot match themselves.
    core = core.replace('            path = Path(directory, name)\n',
                        "            if re.fullmatch(r'\\.adk_exec_[0-9a-f]{8}\\.py', name):\n"
                        '                continue\n'
                        '            path = Path(directory, name)\n')
    header = '''"""Bounded read-only locator for the official skill sandbox."""
import sys

# Preserve the previous launcher's isolated standard-library interpreter.
if __name__ == '__main__' and not (sys.flags.isolated and sys.flags.no_site):
    import subprocess
    raise SystemExit(subprocess.run([sys.executable, '-I', '-S', __file__, *sys.argv[1:]]).returncode)

import ast
import json
import os
import re
import time
from pathlib import Path

'''
    entry = '''
def main():
    try:
        if len(sys.argv) != 3 or sys.argv[1] != '--anchors':
            raise ValueError('Expected --anchors followed by one JSON string')
        raw = sys.argv[2]
        if len(raw) > 4096:
            raise ValueError('Input exceeds 4096 characters')
        data = json.loads(raw)
        if isinstance(data, list) and len(data) == 3:
            data = dict(zip(('paths', 'symbols', 'terms'), data))
        result = locate(Path('/workspace'), data)
    except (ValueError, TypeError, OSError, RecursionError) as exc:
        result = {'status': 'unavailable', 'reason': str(exc)[:160], 'partial': True}
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    main()
'''
    files['skills/code-locator/scripts/locate_code.py'] = (header + core + entry).encode()
    files['skills/code-locator/SKILL.md'] = rb'''---
name: code-locator
description: Run the read-only repository locator required by workflow step 1 before graph queries and EASY/HARD triage.
---
Run once with run_skill_script, skill_name="code-locator", file_path="scripts/locate_code.py".
Pass args as an object with one key, anchors: a JSON string containing [paths, symbols, terms].
Use at most six exact task anchors per array and at least one overall: relative paths, dotted symbols, or distinctive literal/error terms. JSON-escape quotes and newlines.
Example args: {"anchors":"[[\"pkg/client.py\"],[\"Client.send\"],[\"DecodeError\"]]"}.
The script scans /workspace and returns bounded JSON with paths, lines, symbols and test candidates. It never edits files or decides EASY/HARD. no_match/unavailable/partial means incomplete evidence, not HARD by itself. Use returned observed symbols for the main workflow's graph queries.
'''
    for name, data in files.items():
        target = ROOT / 'submission' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    output = ROOT / 'outputs'
    output.mkdir(exist_ok=True)
    zh = (BASE / 'outputs/prompt-zh-user-rewrite-2026-11-14.md').read_text(encoding='utf-8').split('\n定位命令：', 1)[0].rstrip() + '\n'
    assert zh.count('通过 run_command 执行定位脚本') == 1
    zh = zh.replace('通过 run_command 执行定位脚本', '加载 code-locator 技能并执行其定位脚本')
    (output / 'prompt-zh.md').write_text(zh, encoding='utf-8')
    spec = importlib.util.spec_from_file_location('old_builder', OLD / 'build_candidate.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    data = builder.package(files)
    (ROOT / 'submission.zip').write_bytes(data)
    manifest = {
        'candidate': 'EXP003 V8 skill-locator12m',
        'base_zip_sha256': hashlib.sha256(base_zip).hexdigest(),
        'zip_bytes': len(data), 'zip_sha256': hashlib.sha256(data).hexdigest(),
        'prompt_bytes': len(files['prompts/system.md']),
        'changed_files': [n for n in before if before[n] != files[n]],
        'added_files': sorted(set(files) - set(before)),
        'unchanged_files': sorted(n for n in before if before[n] == files[n]),
        'files': {n: hashlib.sha256(v).hexdigest() for n, v in sorted(files.items())},
        'model_evaluation_run': False, 'kaggle_push': False, 'scoring_submission': False,
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (output / 'migration.diff').write_text(''.join(''.join(difflib.unified_diff(
        before.get(n, b'').decode().splitlines(True), files[n].decode().splitlines(True),
        fromfile='v7/' + n, tofile='v8/' + n)) for n in files if files[n] != before.get(n)), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
