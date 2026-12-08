"""CPU checks for packaging guards; these do not replace the official validator."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("package_candidate", ROOT / "package/package_candidate.py")
candidate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(candidate)


class StopBeforeOfficialInstall(Exception):
    pass


class CandidatePreflight(unittest.TestCase):
    def fixture(self, root):
        (root / "working").mkdir()
        inputs = root / "input"
        inputs.mkdir()
        source = inputs / "completed-training/adapter"
        source.mkdir(parents=True)
        (inputs / "gemma-4-developer-agent-wheelhouse").mkdir()
        for prefix in ("adk_submission-", "adk_eval_core-", "swegemma-", "google_adk-", "google_genai-", "safetensors-"):
            (inputs / "gemma-4-developer-agent-wheelhouse" / (prefix + "fixture.whl")).write_bytes(b"fixture")
        config = {"r": 16, "target_modules": ["q_proj", "o_proj"]}
        (source / "adapter_config.json").write_text(json.dumps(config), encoding="utf-8")
        header = {}
        for i in range(35):
            for projection in ("q_proj", "o_proj"):
                for factor in ("A", "B"):
                    name = f"base_model.model.model.language_model.layers.{i}.self_attn.{projection}.lora_{factor}.weight"
                    offset = len(header) * 64
                    header[name] = {"dtype": "F32", "shape": [16, 1] if factor == "A" else [1, 16],
                                    "data_offsets": [offset, offset + 64]}
        data = json.dumps(header).encode()
        (source / "adapter_model.safetensors").write_bytes(struct.pack("<Q", len(data)) + data + bytes(64 * len(header)))
        metrics = {"base_model": "gemma-4-e2b-it-qat-q4_0-unquantized", "training": {
            "steps": 600, "rank": 16, "layers": 35, "initial_validation_loss": 2.0,
            "final_validation_loss": 1.5, "adapter_logit_max_abs_delta": 0.2}}
        metric_file = source.parent / "exp004-metrics.json"
        metric_file.write_text(json.dumps(metrics), encoding="utf-8")
        return inputs, source, metric_file, metrics

    def run_candidate(self, root, inputs):
        def remap(value):
            if value == "/kaggle/input":
                return inputs
            if value == "/kaggle/working":
                return root / "working"
            return Path(value)
        with patch.object(candidate, "Path", remap), patch.object(candidate.subprocess, "run",
                side_effect=StopBeforeOfficialInstall) as install:
            try:
                candidate.main()
            finally:
                self.install_calls = install.call_count

    def test_embedded_templates_match_and_materialize(self):
        for name, content in candidate.FILES.items():
            self.assertEqual(content, (ROOT / "submission" / name).read_text(encoding="utf-8"), name)
        with tempfile.TemporaryDirectory(prefix="exp004-package-") as folder:
            root = Path(folder)
            inputs, source, _, _ = self.fixture(root)
            with self.assertRaises(StopBeforeOfficialInstall):
                self.run_candidate(root, inputs)
            output = root / "working/submission"
            names = {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()}
            expected = set(candidate.FILES) | {"adapters/e2b_swe_lora/adapter_config.json", "adapters/e2b_swe_lora/adapter_model.safetensors"}
            self.assertEqual(names, expected)
            for name in ("adapter_config.json", "adapter_model.safetensors"):
                self.assertEqual((source / name).read_bytes(), (output / "adapters/e2b_swe_lora" / name).read_bytes())

    def test_reject_invalid_metrics(self):
        cases = [("base_model", "wrong-model"), ("steps", 99), ("rank", 8),
                 ("final_validation_loss", float("nan")), ("adapter_logit_max_abs_delta", 0)]
        for key, value in cases:
            with self.subTest(key=key), tempfile.TemporaryDirectory(prefix="exp004-package-") as folder:
                root = Path(folder)
                inputs, _, path, metrics = self.fixture(root)
                (metrics if key == "base_model" else metrics["training"])[key] = value
                path.write_text(json.dumps(metrics), encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    self.run_candidate(root, inputs)
                self.assertEqual(self.install_calls, 0)

    def test_reject_missing_or_ambiguous_training(self):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate), tempfile.TemporaryDirectory(prefix="exp004-package-") as folder:
                root = Path(folder)
                inputs, _, path, _ = self.fixture(root)
                if duplicate:
                    (inputs / "exp004-metrics.json").write_bytes(path.read_bytes())
                else:
                    path.unlink()
                with self.assertRaisesRegex(RuntimeError, "Expected one"):
                    self.run_candidate(root, inputs)

    def test_reject_bad_adapter_config_and_header(self):
        for kind in ("rank", "targets", "truncated", "oversized", "visual"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory(prefix="exp004-package-") as folder:
                root = Path(folder)
                inputs, source, _, _ = self.fixture(root)
                if kind in ("rank", "targets"):
                    config = {"r": 8 if kind == "rank" else 16,
                              "target_modules": ["v_proj"] if kind == "targets" else ["q_proj", "o_proj"]}
                    (source / "adapter_config.json").write_text(json.dumps(config), encoding="utf-8")
                else:
                    payload = b"" if kind == "truncated" else struct.pack("<Q", 2**30)
                    if kind == "visual":
                        header = json.dumps({"model.vision_tower.q_proj.lora_A.weight": {}}).encode()
                        payload = struct.pack("<Q", len(header)) + header
                    (source / "adapter_model.safetensors").write_bytes(payload)
                with self.assertRaises((RuntimeError, struct.error)):
                    self.run_candidate(root, inputs)
                self.assertEqual(self.install_calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
