"""CPU checks of exact V2 preservation and packaging failure paths."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("candidate", HERE / "kernel/package_candidate.py")
candidate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(candidate)


class PackageTests(unittest.TestCase):
    def test_only_adapter_declarations_change(self):
        original = candidate.baseline_files()
        expected = candidate.with_adapter(original)
        historical = HERE.parent / "EXP003/outputs/v2/triage_submission"
        for name in original:
            self.assertEqual(original[name], (historical / name).read_bytes())
            if name in ("agent.yaml", "code_analyzer.yaml"):
                self.assertEqual(expected[name].replace(b"adapter: exp011_easy13\n", b""), original[name])
            else:
                self.assertEqual(expected[name], original[name])

    def test_reject_wrong_historical_archive(self):
        with patch.object(candidate, "BASELINE_SHA256", "0" * 64):
            with self.assertRaisesRegex(RuntimeError, "archive hash"):
                candidate.baseline_files()

    def test_reject_modified_model_or_existing_adapter(self):
        for value in (b"model: wrong\n", b"model: " + candidate.MODEL.encode() + b"\nadapter: wrong\n"):
            files = candidate.baseline_files()
            files["agent.yaml"] = value
            with self.assertRaisesRegex(RuntimeError, "model declaration"):
                candidate.with_adapter(files)

    def test_reject_missing_or_wrong_adapter(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(FileNotFoundError):
                candidate.check_source(root)
            (root / "adapter_config.json").write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
                candidate.check_source(root)

    def test_reject_missing_extra_and_changed_files(self):
        expected = candidate.with_adapter(candidate.baseline_files())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, data in expected.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(data)
            for name in ("adapter_config.json", "adapter_model.safetensors"):
                path = root / "adapters" / candidate.ADAPTER / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            candidate.check_files(root, expected)
            extra = root / "unexpected.txt"
            extra.write_text("unexpected")
            with self.assertRaisesRegex(RuntimeError, "extra files"):
                candidate.check_files(root, expected)
            extra.unlink()
            (root / "prompts/system.md").write_text("changed")
            with self.assertRaisesRegex(RuntimeError, "Unexpected V2 change"):
                candidate.check_files(root, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
