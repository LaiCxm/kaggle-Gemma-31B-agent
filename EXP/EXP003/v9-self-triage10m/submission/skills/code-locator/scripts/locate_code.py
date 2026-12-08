"""Bounded read-only locator for the official skill sandbox."""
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

SKIP = {'.git', '.venv', 'venv', '__pycache__', 'node_modules', 'vendor', 'build', 'dist',
        'docs', 'docs_src', 'examples', '.tox', '.mypy_cache', '.pytest_cache'}


def validate(data):
    if not isinstance(data, dict) or set(data) - {'paths', 'symbols', 'terms'}:
        raise ValueError('Expected only paths, symbols, terms arrays')
    result = {}
    for key in ('paths', 'symbols', 'terms'):
        values = data.get(key, [])
        if not isinstance(values, list) or len(values) > 6:
            raise ValueError('Each field must be an array of at most six strings')
        clean = []
        for item in values:
            if not isinstance(item, str) or not 1 <= len(item) <= 120 or any(ord(c) < 32 for c in item):
                raise ValueError('Anchors must be short nonempty strings without control characters')
            if key == 'paths':
                item = item.removeprefix('/workspace/').replace('\\', '/')
                if not item or item.startswith('/') or ':' in item or '..' in item.split('/'):
                    raise ValueError('Paths must stay inside the repository')
            if key == 'symbols' and not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', item):
                raise ValueError('Symbols must be dotted identifiers')
            if key == 'terms' and len(item.strip()) < 2:
                raise ValueError('Terms must contain at least two characters')
            if item not in clean:
                clean.append(item)
        result[key] = clean
    if not any(result.values()):
        raise ValueError('Provide at least one exact task anchor')
    return result


def symbols_at(text, lines):
    """Return observed Python definitions containing a matching line, most local first."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    found, stack = [], [(tree, '')]
    while stack:
        node, prefix = stack.pop()
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix += node.name
            if any(node.lineno <= line <= node.end_lineno for line in lines):
                found.append((node.end_lineno - node.lineno, prefix, node.lineno))
            prefix += '.'
        stack.extend((child, prefix) for child in ast.iter_child_nodes(node))
    return [{'name': name, 'line': line} for _, name, line in sorted(found)[:2]]


def locate(root, anchors):
    anchors = validate(anchors)
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Workspace must be a directory')
    start, scanned, entries = time.monotonic(), 0, 0
    limitations, candidates = set(), []
    needles = list(dict.fromkeys([s.rsplit('.', 1)[-1].lower() for s in anchors['symbols']] +
                                [s.lower() for s in anchors['terms']]))
    def onerror(_):
        limitations.add('unreadable_directory')
    exhausted = False
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        entries += len(dirs)
        if time.monotonic() - start >= 4 or scanned >= 600 or entries > 4000:
            limitations.add('scan_limit')
            break
        if any(Path(directory, d).is_symlink() for d in dirs if d not in SKIP):
            limitations.add('skipped_link_or_special_file')
        dirs[:] = sorted((d for d in dirs if not Path(directory, d).is_symlink() and
                          (d not in SKIP or any(p.startswith(Path(directory, d).relative_to(root).as_posix() + '/')
                                               for p in anchors['paths']))),
                         key=lambda d: (d in {'tests', 'test', 'testing'},
                                        not (d == 'src' or Path(directory, d, '__init__.py').is_file()), d))
        for name in sorted(names):
            entries += 1
            if time.monotonic() - start >= 4 or scanned >= 600 or entries > 4000:
                limitations.add('scan_limit')
                exhausted = True
                break
            if re.fullmatch(r'\.adk_exec_[0-9a-f]{8}\.py', name):
                continue
            path = Path(directory, name)
            rel = path.relative_to(root).as_posix()
            direct = any(rel == p or rel.endswith('/' + p) for p in anchors['paths'])
            if not direct and path.suffix not in {'.py', '.pyi'}:
                continue
            try:
                if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                    limitations.add('skipped_link_or_special_file')
                    continue
                if len(rel) > 240:
                    limitations.add('long_path')
                    continue
                scanned += 1
                with path.open('rb') as handle:
                    raw = handle.read(98305)
            except OSError:
                limitations.add('unreadable_file')
                continue
            if b'\0' in raw:
                limitations.add('binary_file')
                continue
            if len(raw) > 98304:
                limitations.add('file_prefix_only')
            text = raw[:98304].decode('utf-8', errors='replace')
            if '\ufffd' in text:
                limitations.add('encoding_replacement')
            hits = [(i, line.strip()) for i, line in enumerate(text.splitlines(), 1)
                    if any(needle in line.lower() for needle in needles)]
            if not direct and not hits:
                continue
            # This score ranks locations only. It is deliberately not returned as difficulty.
            score = 20 * direct + min(len(hits), 6)
            chosen = hits[:2]
            candidates.append((score, {
                'path': rel,
                'symbols': symbols_at(text, [i for i, _ in chosen]) if path.suffix in {'.py', '.pyi'} else [],
                'hits': [{'line': i, 'text': line[:120]} for i, line in chosen],
                'explicit_path_match': direct,
            }))
        if exhausted:
            break
    candidates.sort(key=lambda pair: (-pair[0], pair[1]['path']))
    def is_test(item):
        p = Path(item['path'])
        return bool({'tests', 'test', 'testing'} & set(p.parts)) or p.name.startswith('test_') or p.stem.endswith('_test')
    sources = [item for _, item in candidates if not is_test(item)][:3]
    tests = [item for _, item in candidates if is_test(item)][:1]
    result = {'status': 'ok' if sources or tests else 'no_match', 'scanned_files': scanned,
              'partial': bool(limitations), 'limitations': sorted(limitations),
              'candidates': sources, 'test_candidates': tests}
    while len(json.dumps(result)) > 3500:
        result['partial'] = True
        if 'output_limit' not in result['limitations']:
            result['limitations'].append('output_limit')
        if result['test_candidates']:
            result['test_candidates'].pop()
        elif len(result['candidates']) > 1:
            result['candidates'].pop()
        else:
            result['candidates'][0]['hits'] = []
            result['candidates'][0]['symbols'] = []
    return result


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
