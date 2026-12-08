"""Offline contract checks for the EXP009 trajectory-generation kernel."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
EXP = Path(__file__).resolve().parent
KERNEL = EXP / "kernel" / "qwen_swe_trajectory_generation.py"
JSONL = ROOT / "EXP" / "EXP008" / "outputs" / "run-v1-final" / "exp008" / "classifications.jsonl"


def load_kernel():
    spec = importlib.util.spec_from_file_location("exp009_kernel", KERNEL)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class EXP009Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_kernel()

    def test_exact_exp008_easy_set(self):
        expected = {
            row["instance_id"]
            for row in (json.loads(line) for line in JSONL.read_text(encoding="utf-8").splitlines())
            if row["classification"] == "EASY"
        }
        self.assertEqual(len(expected), 29)
        self.assertEqual(set(self.module.EASY_TASK_IDS), expected)
        self.assertEqual(len(set(self.module.EASY_TASK_IDS)), 29)

    def test_budget_contract(self):
        source = KERNEL.read_text(encoding="utf-8")
        self.assertIn('parser.add_argument("--command-timeout-seconds", type=int, default=240)', source)
        self.assertIn('parser.add_argument("--task-time-limit-seconds", type=int, default=600)', source)
        self.assertIn('parser.add_argument("--max-tool-calls", type=int, default=28)', source)
        self.assertIn('parser.add_argument("--max-turns", type=int, default=100)', source)
        self.assertIn('args.output_dir = "/kaggle/working/exp009"', source)
        self.assertEqual(self.module.WorkspaceTools(Path.cwd(), 240).max_command_seconds, 240)

    def test_metadata_is_cpu_internet_kernel(self):
        metadata = json.loads((EXP / "kernel" / "kernel-metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["code_file"], "qwen_swe_trajectory_generation.py")
        self.assertFalse(metadata["enable_gpu"])
        self.assertTrue(metadata["enable_internet"])
        self.assertEqual(metadata["competition_sources"], ["gemma-4-developer-agent"])
        self.assertTrue(metadata["is_private"])
        self.assertEqual(metadata["dataset_sources"], ["laicxm/exp009-siliconflow-credentials"])

    def test_private_key_from_both_supported_mount_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(self.module.read_private_credential(root))
            for prefix in [root, root / "datasets" / "laicxm"]:
                folder = prefix / self.module.PRIVATE_CREDENTIAL_DATASET
                folder.mkdir(parents=True)
                path = folder / "siliconflow_api_key.txt"
                path.write_text("sk-unit-test-only-credential\n", encoding="utf-8")
                self.assertEqual(self.module.read_private_credential(root), "sk-unit-test-only-credential")
                path.unlink()

    def test_malformed_private_key_is_rejected_without_logging_value(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / self.module.PRIVATE_CREDENTIAL_DATASET
            folder.mkdir()
            for value in ["", "bad-value", "sk-test\nembedded-whitespace"]:
                (folder / "siliconflow_api_key.txt").write_text(value, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "empty or malformed") as exc:
                    self.module.read_private_credential(root)
                if value:
                    self.assertNotIn(value, str(exc.exception))

    def test_prompt_does_not_expose_reference_patch(self):
        prompt = self.module.task_prompt({
            "repo": "org/repo",
            "problem_statement": "issue",
            "hints_text": "hint",
        })
        self.assertNotIn("reference patch", prompt.lower())
        self.assertNotIn("test_patch", prompt)

    def config(self, root, **overrides):
        values = dict(input_root=root, output_dir=root / "out", base_url="https://example.invalid",
                      model=self.module.DEFAULT_MODEL, api_key="test-only", max_tasks=29,
                      max_turns=100, request_timeout_seconds=90, command_timeout_seconds=240,
                      task_time_limit_seconds=600, max_tool_calls=28, max_output_tokens=16384,
                      temperature=0.2)
        values.update(overrides)
        return self.module.Config(**values)

    def run_mock_task(self, root, config, response):
        task = dict(instance_id="fastapi_15588", repo="fastapi/fastapi",
                    problem_statement="issue", hints_text="")
        with mock.patch.object(self.module, "extract_snapshot", side_effect=lambda s, w: w.mkdir(parents=True)), \
             mock.patch.object(self.module, "call_api", side_effect=response), \
             mock.patch.object(self.module.WorkspaceTools, "get_status", return_value="{}"), \
             mock.patch.object(self.module.WorkspaceTools, "submit_patch", autospec=True,
                               side_effect=lambda tool: (setattr(tool, "submitted", True) or "{}")), \
             mock.patch.object(self.module, "capture_workspace_patch", return_value=""):
            return self.module.run_task(task, root / "unused.tgz", config, root / "workspaces")

    def test_multi_tool_response_never_exceeds_28_calls(self):
        calls = [{"id": str(i), "type": "function", "function": {
            "name": "get_status", "arguments": "{}"}} for i in range(35)]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            record = self.run_mock_task(root, self.config(root), lambda *_a, **_k: {
                "choices": [{"message": {"content": "", "tool_calls": calls}}]})
        self.assertEqual(record["tool_calls"], 28)
        self.assertEqual(record["stop_reason"], "max_tool_calls_reached_28")
        self.assertEqual(record["task_status"], "interrupted")

    def test_request_cannot_take_more_than_remaining_task_budget(self):
        seen = []
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def response(config, messages):
                seen.append(config.request_timeout_seconds)
                return {"choices": [{"message": {"content": "finished"}}]}
            record = self.run_mock_task(root, self.config(root, task_time_limit_seconds=10), response)
        self.assertGreater(seen[0], 0)
        self.assertLessEqual(seen[0], 10)
        self.assertFalse(record["submitted"])
        self.assertEqual(record["task_status"], "interrupted")

    def test_deadline_is_checked_before_any_returned_tool(self):
        clock = {"now": 0.0}
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(self.module.time, "monotonic", side_effect=lambda: clock["now"]):
            root = Path(d)
            def response(*args):
                clock["now"] = 601.0
                return {"choices": [{"message": {"tool_calls": [{"id": "late", "function": {
                    "name": "get_status", "arguments": "{}"}}]}}]}
            record = self.run_mock_task(root, self.config(root), response)
        self.assertEqual(record["tool_calls"], 0)
        self.assertEqual(record["stop_reason"], "task_time_limit_reached_600s")

    def test_command_timeout_is_240_seconds(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(self.module.subprocess, "run") as run:
            run.return_value = mock.Mock(stdout="ok", stderr="", returncode=0)
            self.module.WorkspaceTools(Path(d), 240).run_command("echo ok")
            self.assertEqual(run.call_args.kwargs["timeout"], 240)

    def test_missing_secret_stops_before_extraction_and_api(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with mock.patch.object(sys, "argv", ["exp009", "--run", "--input-root", str(ROOT / ".kaggle_data"),
                                                "--output-dir", str(root)]), \
                 mock.patch.object(self.module, "get_api_key", return_value=None), \
                 mock.patch.object(self.module, "extract_snapshot") as extract, \
                 mock.patch.object(self.module, "call_api") as api:
                with self.assertRaisesRegex(RuntimeError, "SILICONFLOW_API_KEY unavailable"):
                    self.module.main()
            self.assertFalse(extract.called)
            self.assertFalse(api.called)
            self.assertEqual(json.loads((root / "run_state.json").read_text())["status"], "blocked_missing_secret")
            self.assertFalse((root / "trajectories.raw.jsonl").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
