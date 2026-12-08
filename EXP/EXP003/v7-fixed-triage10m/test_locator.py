"""Offline behavior, hostile-input and exact-launcher checks; no model/API calls."""
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
from locator import locate, symbols_at, validate
from build_candidate import INPUT_TEMPLATE, launcher

SOURCE = Path(__file__).with_name('locator.py')


class LocatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gemma-locator-')
        self.root = Path(self.temp.name)
        self.write('pkg/client.py', 'class Client:\n    def send(self, payload):\n        raise DecodeError(payload)\n')
        self.write('tests/test_client.py', 'def test_send():\n    assert "DecodeError"\n')

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*') if p.is_file() and not p.is_symlink()}

    def run_cli(self, raw, *, code=None):
        args = [sys.executable, '-I', '-S']
        args += ['-c', code] if code else [str(SOURCE)]
        result = subprocess.run(args, input=raw, cwd=self.root, capture_output=True,
                                encoding='utf-8', errors='strict', timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def test_locations_symbols_and_test_path(self):
        result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['candidates'][0]['path'], 'pkg/client.py')
        self.assertIn({'name': 'Client.send', 'line': 2}, result['candidates'][0]['symbols'])
        self.assertEqual(result['test_candidates'][0]['path'], 'tests/test_client.py')
        self.assertFalse(result['partial'])
        self.assertNotIn('difficulty', result)

    def test_explicit_path_without_keywords(self):
        result = locate(self.root, {'paths': ['/workspace/pkg/client.py']})
        self.assertTrue(result['candidates'][0]['explicit_path_match'])
        self.assertEqual(result['candidates'][0]['hits'], [])

    def test_explicit_non_python_file(self):
        self.write('settings.toml', 'key = "value"\n')
        result = locate(self.root, {'paths': ['settings.toml']})
        self.assertEqual(result['candidates'][0]['path'], 'settings.toml')

    def test_empty_repository(self):
        with tempfile.TemporaryDirectory() as empty:
            result = locate(empty, {'terms': ['DecodeError']})
        self.assertEqual(result['status'], 'no_match')
        self.assertEqual(result['scanned_files'], 0)

    def test_no_match_is_not_hard(self):
        result = locate(self.root, {'symbols': ['DoesNotExist']})
        self.assertEqual(result['status'], 'no_match')
        self.assertNotIn('HARD', json.dumps(result))

    def test_invalid_inputs(self):
        cases = [None, [], {}, {'extra': []}, {'paths': 'file.py'}, {'terms': [None]},
                 {'terms': ['']}, {'terms': ['x']}, {'terms': ['x\ny']}, {'terms': ['a' * 121]},
                 {'terms': ['xx'] * 7}, {'paths': ['../secret.py']}, {'paths': ['/etc/passwd']},
                 {'paths': ['C:\\secret.py']}, {'symbols': ["__import__('os')"]}]
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate(data)

    def test_ignored_dependency_and_git_directories(self):
        self.write('.git/secret.py', 'DecodeError\n')
        self.write('.venv/lib/secret.py', 'DecodeError\n')
        self.write('node_modules/secret.py', 'DecodeError\n')
        result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['scanned_files'], 2)

    def test_explicit_path_overrides_docs_skip(self):
        self.write('docs/helper.py', '# DecodeError\n')
        default = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(default['scanned_files'], 2)
        explicit = locate(self.root, {'paths': ['docs/helper.py']})
        self.assertEqual(explicit['candidates'][0]['path'], 'docs/helper.py')

    def test_symlinks_do_not_escape_or_recurse(self):
        with tempfile.TemporaryDirectory() as outside:
            external = Path(outside) / 'secret.py'
            external.write_text('DecodeError\n')
            try:
                (self.root / 'leak.py').symlink_to(external)
                (self.root / 'cycle').symlink_to(self.root, target_is_directory=True)
            except OSError as exc:
                self.skipTest('OS does not permit unprivileged symlinks: ' + str(exc))
            result = locate(self.root, {'terms': ['DecodeError']})
        paths = [item['path'] for item in result['candidates']]
        self.assertNotIn('leak.py', paths)
        self.assertTrue(result['partial'])

    def test_large_binary_and_non_utf8_files(self):
        (self.root / 'binary.py').write_bytes(b'\0DecodeError')
        (self.root / 'large.py').write_bytes(b'# DecodeError\n' + b'x' * 110000)
        (self.root / 'encoded.py').write_bytes(b'# DecodeError \xff\n')
        result = locate(self.root, {'terms': ['DecodeError']})
        self.assertTrue(result['partial'])
        for flag in ('binary_file', 'file_prefix_only', 'encoding_replacement'):
            self.assertIn(flag, result['limitations'])

    def test_syntax_error_keeps_textual_evidence(self):
        self.write('broken.py', 'def bad(:\n    DecodeError\n')
        result = locate(self.root, {'paths': ['broken.py'], 'terms': ['DecodeError']})
        item = result['candidates'][0]
        self.assertEqual(item['path'], 'broken.py')
        self.assertEqual(item['symbols'], [])
        self.assertEqual(item['hits'][0]['line'], 2)

    def test_async_nested_symbols(self):
        result = symbols_at('class Outer:\n    class Inner:\n        async def run(self):\n            pass\n', [4])
        self.assertEqual(result[0], {'name': 'Outer.Inner.run', 'line': 3})

    def test_deadline_is_bounded_and_reports_partial(self):
        with patch('locator.time.monotonic', side_effect=[0, 5]):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['scanned_files'], 0)
        self.assertIn('scan_limit', result['limitations'])

    def test_file_count_cap(self):
        for i in range(605):
            self.write(f'many/f{i:04}.py', '# DecodeError\n')
        with patch('locator.time.monotonic', return_value=0):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['scanned_files'], 600)
        self.assertTrue(result['partial'])

    def test_entry_count_cap(self):
        with patch('locator.os.walk', return_value=[(str(self.root), [], [f'f{i}.txt' for i in range(5000)])]):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['scanned_files'], 0)
        self.assertIn('scan_limit', result['limitations'])

    def test_directory_only_tree_respects_limits(self):
        with patch('locator.os.walk', return_value=[(str(self.root), ['dir'] * 4001, [])]):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertIn('scan_limit', result['limitations'])
        with patch('locator.os.walk', return_value=[(str(self.root), [], [])]), \
             patch('locator.time.monotonic', side_effect=[0, 5]):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertIn('scan_limit', result['limitations'])

    def test_unreadable_file(self):
        with patch('pathlib.Path.open', side_effect=PermissionError('denied')):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(result['status'], 'no_match')
        self.assertIn('unreadable_file', result['limitations'])

    def test_unreadable_directory(self):
        def fail_walk(*args, **kwargs):
            kwargs['onerror'](PermissionError('denied'))
            return iter(())
        with patch('locator.os.walk', side_effect=fail_walk):
            result = locate(self.root, {'terms': ['DecodeError']})
        self.assertIn('unreadable_directory', result['limitations'])

    def test_output_is_bounded(self):
        for i in range(8):
            self.write(f'long{i}/module.py', 'def ' + 'f' * 1000 + '():\n    "' + 'DecodeError' * 100 + '"\n')
        result = locate(self.root, {'terms': ['DecodeError']})
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=False)), 3500)
        self.assertLessEqual(len(result['candidates']), 3)
        self.assertLessEqual(len(result['test_candidates']), 1)

    def test_read_only_and_repository_code_not_imported(self):
        self.write('json.py', 'raise RuntimeError("REPOSITORY CODE EXECUTED")\n')
        self.write('ast.py', 'raise RuntimeError("REPOSITORY CODE EXECUTED")\n')
        before = self.snapshot()
        result = self.run_cli(json.dumps({'terms': ['DecodeError']}))
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(before, self.snapshot())

    def test_bad_stdin_returns_structured_unavailable(self):
        for raw in ('', '{', '[]', '{}', ' ' * 4097):
            with self.subTest(raw=raw[:20]):
                self.assertEqual(self.run_cli(raw)['status'], 'unavailable')

    def test_array_form_avoids_instruction_template_braces(self):
        raw = json.dumps([[], [], ['DecodeError']])
        self.assertNotIn('{', raw)
        self.assertEqual(self.run_cli(raw), locate(self.root, {'terms': ['DecodeError']}))

    def test_shell_metacharacters_are_data(self):
        result = self.run_cli(json.dumps({'terms': ["$(touch PWNED);`id`'"]}))
        self.assertEqual(result['status'], 'no_match')
        self.assertFalse((self.root / 'PWNED').exists())

    def test_unicode_input_paths_and_output_bound(self):
        self.write('pkg/中文.py', '# distinctive_🦊\n')
        result = self.run_cli(json.dumps([[], [], ['distinctive_🦊']], ensure_ascii=False))
        self.assertEqual(result['candidates'][0]['path'], 'pkg/中文.py')
        self.assertLessEqual(len(json.dumps(result)), 3500)

    def test_embedded_launcher_runs_exact_source(self):
        command = launcher(SOURCE.read_bytes())
        args = shlex.split(command.splitlines()[0])
        self.assertEqual(args[:4], ['python3', '-I', '-S', '-c'])
        result = self.run_cli(json.dumps({'terms': ['DecodeError']}), code=args[4])
        self.assertEqual(result, locate(self.root, {'terms': ['DecodeError']}))

    def test_runtime_digest_rejects_corrupted_source(self):
        source = SOURCE.read_bytes()
        command = launcher(source).replace(hashlib.sha256(source).hexdigest(), '0' * 64)
        code = shlex.split(command.splitlines()[0])[4]
        before = self.snapshot()
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code], cwd=self.root,
                                input='[[],[],["DecodeError"]]', capture_output=True,
                                encoding='utf-8', timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('AssertionError', result.stderr)
        self.assertEqual(before, self.snapshot())

    def test_concurrent_runs_do_not_modify_repository(self):
        before = self.snapshot()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: locate(self.root, {'terms': ['DecodeError']}), range(8)))
        self.assertTrue(all(item == results[0] for item in results))
        self.assertEqual(before, self.snapshot())

    def test_interruption_leaves_no_artifacts(self):
        before = self.snapshot()
        with patch('locator.symbols_at', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            locate(self.root, {'terms': ['DecodeError']})
        self.assertEqual(before, self.snapshot())

    @unittest.skipUnless(os.name == 'posix', 'Exact bash heredoc is tested on Linux/WSL')
    def test_exact_bash_command_and_heredoc_injection(self):
        before = self.snapshot()
        for anchor in ['DecodeError', 'xx\nTRIAGE_INPUT\ntouch PWNED', "$(touch PWNED);`id`'"]:
            raw = json.dumps([[], [], [anchor]])
            command = launcher(SOURCE.read_bytes()).replace(INPUT_TEMPLATE, raw)
            run = subprocess.run(['bash', '-c', command], cwd=self.root, capture_output=True,
                                 encoding='utf-8', timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(run.stdout)
            self.assertIn(result['status'], ('ok', 'no_match', 'unavailable'))
            self.assertEqual(before, self.snapshot())


if __name__ == '__main__':
    unittest.main(verbosity=2)
