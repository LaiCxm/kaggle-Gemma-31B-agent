"""Offline checks for the isolated Terra teacher variant; no paid requests."""

import ast
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest import mock


EXP = Path(__file__).resolve().parents[1]
KERNEL = EXP / "terra" / "kernel" / "teacher_trajectory_generation.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


baseline_tests = load("exp009_baseline_tests", EXP / "test_exp009.py")


class TerraTests(baseline_tests.EXP009Tests):
    @classmethod
    def setUpClass(cls):
        cls.module = load("exp009_terra", KERNEL)
        cls.baseline = baseline_tests.load_kernel()

    def test_budget_contract(self):
        def defaults(path):
            calls = [n for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                     if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                     and n.func.attr == "add_argument" and n.args and isinstance(n.args[0], ast.Constant)]
            return {n.args[0].value: ast.literal_eval(k.value) for n in calls for k in n.keywords
                    if k.arg == "default" and isinstance(k.value, ast.Constant)
                    and n.args[0].value not in {"--output-dir"}}
        self.assertEqual(defaults(KERNEL), defaults(baseline_tests.KERNEL))
        self.assertEqual(self.module.SYSTEM_PROMPT, self.baseline.SYSTEM_PROMPT)
        self.assertEqual(self.module.TOOLS, self.baseline.TOOLS)
        self.assertEqual(self.module.EASY_TASK_IDS, self.baseline.EASY_TASK_IDS)
        self.assertEqual(self.module.DEFAULT_MODEL, "gpt-6.1-terra")
        self.assertEqual(self.module.DEFAULT_BASE_URL, "https://api.schyler.top/v1")

    def test_metadata_is_cpu_internet_kernel(self):
        m = json.loads((KERNEL.parent / "kernel-metadata.json").read_text(encoding="utf-8"))
        self.assertFalse(m["enable_gpu"])
        self.assertTrue(m["enable_internet"])
        self.assertTrue(m["is_private"])
        self.assertEqual(m["competition_sources"], ["gemma-4-developer-agent"])
        self.assertEqual(m["dataset_sources"], ["laicxm/exp009-terra-credentials"])
        self.assertEqual(m["code_file"], KERNEL.name)

    def test_private_key_from_both_supported_mount_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(self.module.read_private_credential(root))
            for prefix in [root, root / "datasets" / "laicxm"]:
                folder = prefix / self.module.PRIVATE_CREDENTIAL_DATASET
                folder.mkdir(parents=True)
                p = folder / "teacher_api_key.txt"
                p.write_text("sk-unit-test-only-credential\n", encoding="utf-8")
                self.assertEqual(self.module.read_private_credential(root), "sk-unit-test-only-credential")
                p.unlink()

    def test_malformed_private_key_is_rejected_without_logging_value(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / self.module.PRIVATE_CREDENTIAL_DATASET
            p.mkdir()
            (p / "teacher_api_key.txt").write_text("sk-test\nwhitespace", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "empty or malformed"):
                self.module.read_private_credential(Path(d))

    def test_missing_secret_stops_before_extraction_and_api(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            args = ["terra", "--run", "--input-root", str(baseline_tests.ROOT / ".kaggle_data"),
                    "--output-dir", str(root)]
            with mock.patch.object(sys, "argv", args), mock.patch.object(self.module, "get_api_key", return_value=None), \
                 mock.patch.object(self.module, "extract_snapshot") as extract, mock.patch.object(self.module, "call_api") as api:
                with self.assertRaisesRegex(RuntimeError, "TEACHER_API_KEY unavailable"):
                    self.module.main()
            self.assertFalse(extract.called)
            self.assertFalse(api.called)
            self.assertEqual(json.loads((root / "run_state.json").read_text())["status"], "blocked_missing_secret")

    def response(self):
        return {"model": "gpt-6.1-terra", "status": "completed", "output": [
            {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "encrypted-test-data"},
            {"id": "fc_1", "type": "function_call", "call_id": "call_1", "status": "completed",
             "name": "read_file", "arguments": '{"filepath":"app.py"}'}],
            "usage": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150}}

    def test_function_call_roundtrip_preserves_reasoning_and_call_id(self):
        payload = self.response()
        normalized = self.module.normalize_response(payload, self.module.DEFAULT_MODEL)
        assistant = normalized["choices"][0]["message"]
        self.assertEqual(assistant["tool_calls"][0]["id"], "call_1")
        messages = [{"role": "system", "content": "unchanged"}, assistant,
                    {"role": "tool", "tool_call_id": "call_1", "content": "file contents"}]
        converted = self.module.responses_input(messages)
        self.assertEqual(converted[1:3], payload["output"])
        self.assertEqual(converted[3], {"type": "function_call_output", "call_id": "call_1", "output": "file contents"})
        self.assertEqual(normalized["usage"]["total_tokens"], 150)

    def test_wire_request_retains_temperature_output_limit_and_optional_arguments(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(self.response()).encode()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(self.module.urllib.request, "urlopen", return_value=response) as urlopen:
            self.module.call_api(self.config(Path(d)), [{"role": "user", "content": "issue"}])
            request = urlopen.call_args.args[0]
            body = json.loads(request.data)
            self.assertTrue(request.full_url.endswith("/responses"))
            self.assertEqual(body["temperature"], 0.2)
            self.assertEqual(body["max_output_tokens"], 16384)
            self.assertEqual(urlopen.call_args.kwargs["timeout"], 90)
            self.assertFalse(body["store"])
            read = next(t for t in body["tools"] if t["name"] == "read_file")
            self.assertFalse(read["strict"])
            self.assertEqual(read["parameters"]["required"], ["filepath"])
            self.assertNotIn("messages", body)

    def test_incomplete_or_empty_response_is_never_treated_as_completed(self):
        for payload in [{"output": []}, self.response() | {"status": "incomplete"},
                        self.response() | {"output": [{"type": "function_call", "status": "incomplete"}]}]:
            with self.subTest(payload=payload), self.assertRaises(self.module.APIStopError):
                self.module.normalize_response(payload, "gpt-6.1-terra")

    def test_usage_is_saved_in_raw_task_record(self):
        reply = self.module.normalize_response(self.response(), self.module.DEFAULT_MODEL)
        reply["choices"][0]["message"]["tool_calls"] = [{"id": "end", "function": {"name": "submit_patch", "arguments": "{}"}}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            r = self.run_mock_task(root, self.config(root), lambda *_a, **_k: reply)
        self.assertTrue(r["submitted"])
        self.assertEqual(r["api_usage"][0]["total_tokens"], 150)

    def archive(self, root, kind, name="link", target="target.txt"):
        archive = root / "snapshot.tgz"
        with tarfile.open(archive, "w:gz") as f:
            regular = tarfile.TarInfo("target.txt")
            regular.size = 4
            f.addfile(regular, io.BytesIO(b"safe"))
            member = tarfile.TarInfo(name)
            member.type = kind
            member.linkname = target
            f.addfile(member)
        return archive

    def test_internal_snapshot_symlink_and_hardlink_are_supported(self):
        for kind in [tarfile.SYMTYPE, tarfile.LNKTYPE]:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                self.module.extract_snapshot(self.archive(root, kind), root / "workspace")
                self.assertEqual((root / "workspace/link").read_text(), "safe")

    def test_outside_symlink_hardlink_and_path_traversal_are_rejected(self):
        for kind, name, target in [(tarfile.SYMTYPE, "link", "../../outside"),
                                  (tarfile.LNKTYPE, "link", "../../outside"),
                                  (tarfile.REGTYPE, "../outside", "target.txt"),
                                  (tarfile.REGTYPE, "/absolute-outside", "target.txt"),
                                  (tarfile.CHRTYPE, "device", "target.txt")]:
            with self.subTest(kind=kind, name=name), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                with self.assertRaises((ValueError, tarfile.FilterError)):
                    self.module.extract_snapshot(self.archive(root, kind, name, target), root / "workspace")
                self.assertFalse((root / "outside").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
