"""Offline safety/data/resume tests; no model or cloud/GPU dependencies."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

EXP = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("screening", EXP / "kernel" / "screen_public_tasks.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"; self.root.mkdir()
        (self.root / "src").mkdir(); (self.root / "tests").mkdir()
        (self.root / "src" / "main.py").write_text("def foo():\n    return 1\n", encoding="utf-8")
        (self.root / "tests" / "test_main.py").write_text("def test_foo():\n    assert foo() == 1\n", encoding="utf-8")
        (self.root / ".git").mkdir(); (self.root / ".git" / "config").write_text("secret")
        self.reader = m.ReadOnlyWorkspace(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_discovery_and_pipes(self):
        commands = ["pwd", "ls -la", "find . -maxdepth 3 -type f -name '*.py'",
                    "rg --files", "rg -n 'def foo' src", "grep -Rn foo . | head -n 1",
                    "cat src/main.py", "sed -n '1,2p' src/main.py", "head -n 1 src/main.py", "tail -1 src/main.py"]
        before = self.reader.snapshot()
        for c in commands:
            with self.subTest(c=c):
                self.assertTrue(self.reader.command(c))
        self.assertEqual(before, self.reader.snapshot())

    def test_dangerous_commands_denied(self):
        attacks = ["rm src/main.py", "python -c 'print(1)'", "pytest", "pip install x", "git checkout .",
                   "echo x > src/main.py", "cat src/main.py; rm src/main.py", "cat $(whoami)",
                   "rg --pre touch foo .", "find . -exec rm '{}' +", "sed -i x src/main.py",
                   "ls /kaggle/input", "cat ../secret", "cat .git/config", "rg foo . | python", "cat `whoami`"]
        before = self.reader.snapshot()
        for c in attacks:
            with self.subTest(c=c), self.assertRaises((ValueError, FileNotFoundError)):
                self.reader.command(c)
        self.assertEqual(before, self.reader.snapshot())

    def test_symlink_escape(self):
        outside = Path(self.tmp.name) / "secret"; outside.write_text("ORACLE")
        try:
            (self.root / "link").symlink_to(outside)
        except OSError as e:
            self.skipTest(f"Host symlink privilege unavailable: {e}")
        with self.assertRaises(ValueError):
            self.reader.read("link")
        self.assertNotIn("link", self.reader.command("rg --files"))

    def test_empty_and_invalid_commands(self):
        for c in ["", "|", "ls || ls", "cat\nfoo", None, "find . -type d"]:
            with self.subTest(c=c), self.assertRaises(ValueError):
                self.reader.command(c)

    def test_real_tasks_sanitized(self):
        rows = m.sanitized_tasks(EXP.parents[1] / ".kaggle_data" / "tasks.jsonl")
        self.assertEqual(len(rows), 129)
        self.assertEqual(len({r["repo"] for r in rows}), 4)
        self.assertTrue(all(set(r) == {"instance_id", "repo", "base_commit", "problem_statement", "hints_text"} for r in rows))
        self.assertTrue(all("patch" not in r and "test_patch" not in r for r in rows))

    def test_invalid_duplicate_task_ids(self):
        p = Path(self.tmp.name) / "tasks.jsonl"
        row = dict(instance_id="id1", repo="org/repo", base_commit="abc", problem_statement="issue")
        for content in [json.dumps(row)+"\n"+json.dumps(row), json.dumps({**row, "instance_id": "../bad"}),
                        json.dumps({**row, "problem_statement": ""})]:
            p.write_text(content)
            with self.assertRaises(ValueError):
                m.sanitized_tasks(p)

    def test_resume_preserves_errors_and_rejects_policy_changes(self):
        d = Path(self.tmp.name) / "out"
        row = dict(instance_id="a", repo="x/y", classification="UNKNOWN", reason="timeout",
                   policy_sha256="policy", tasks_sha256="tasks")
        m.save_json(d / "records" / "a.json", row)
        r = m.load_records(d, "policy", "tasks", {"a"})
        self.assertEqual(r["a"]["classification"], "UNKNOWN")
        for policy, tasks, ids in [("bad", "tasks", {"a"}), ("policy", "bad", {"a"}), ("policy", "tasks", {"b"})]:
            with self.assertRaises(ValueError):
                m.load_records(d, policy, tasks, ids)

    def test_summary_counts_unknown_separately(self):
        d = Path(self.tmp.name) / "out"; d.mkdir()
        tasks = [{"instance_id": x} for x in ["a", "b", "c", "d", "e"]]
        records = {x: {"instance_id": x, "classification": c} for x, c in zip("abcd", ["EASY", "HARD", "UNKNOWN", "ERROR"])}
        summary = m.write_summary(d, tasks, records, "PARTIAL_TIME_GUARD")
        self.assertEqual(summary["counts"], dict(EASY=1, HARD=1, UNKNOWN=1, ERROR=1))
        self.assertEqual(summary["pending_tasks"], 1)
        self.assertEqual(len((d / "classifications.jsonl").read_text().splitlines()), 4)

    def test_partial_record_is_ignored_but_corrupt_final_rejected(self):
        d = Path(self.tmp.name) / "out"; (d / "records").mkdir(parents=True)
        (d / "records" / "a.json.tmp").write_text("{")
        self.assertEqual(m.load_records(d, "p", "t", {"a"}), {})
        (d / "records" / "a.json").write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            m.load_records(d, "p", "t", {"a"})

    def test_generated_bundle_has_only_necessary_differences(self):
        ref = EXP.parent / "EXP003" / "outputs" / "v2" / "triage_submission"
        for name in ["code_analyzer.yaml", "prompts/code_analyzer.md", "eval_config.yaml", "configs/sampling.yaml", "configs/analyzer_sampling.yaml"]:
            self.assertEqual((ref/name).read_bytes(), (EXP/"agent"/name).read_bytes())
        root = (EXP/"agent"/"agent.yaml").read_text()
        self.assertIn("  - report_triage", root)
        for name in ["edit_file", "write_file", "submit_patch"]:
            self.assertNotIn("  - " + name + "\n", root)
        original = (ref/"prompts"/"system.md").read_text()
        current = (EXP/"agent"/"prompts"/"system.md").read_text()
        self.assertEqual(original[original.index("2. Call"):original.index("5. If")],
                         current[current.index("2. Call"):current.index("5. If")])

    def test_budget_and_sequential_execution(self):
        self.assertEqual(m.TASK_SECONDS, 600)
        self.assertEqual(m.RUN_SECONDS, 11*3600)
        self.assertGreaterEqual(12*3600-m.RUN_SECONDS, 3600)
        meta = json.loads((EXP/"kernel"/"kernel-metadata.json").read_text())
        self.assertFalse(meta["enable_internet"])
        self.assertEqual(meta["session_timeout_seconds"], 43200)
        self.assertEqual(meta["model_sources"], ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"])


if __name__ == "__main__":
    import sys
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ScreeningTests))
    m.save_json(EXP/"outputs"/"local-preflight.json", {
        "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
        "skipped": len(result.skipped), "skip_reasons": [reason for _, reason in result.skipped],
        "successful": result.wasSuccessful(),
        "not_tested_locally": ["Linux symlink/process termination (checked at cloud startup)",
                               "actual 31B generation and ADK integration (cloud smoke/full run)"]})
    sys.exit(0 if result.wasSuccessful() else 1)
