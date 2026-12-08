"""CPU preflight; no E2B weights or GPU are required.

Run: python EXP/EXP004/test_train_lora.py
The optional outputs/preflight-libs directory contains the same pinned training
dependencies without changing the workstation's Python environment.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "outputs" / "preflight-libs"))
sys.path.insert(0, str(ROOT / "kernel"))
KIT = ROOT.parents[1] / ".kaggle_tmp/weekly-2026-10-12/github/swe-kit-source/src"
sys.path.insert(0, str(KIT))
import train_lora as train


class TokenizerStub:
    def encode(self, text, add_special_tokens=False):
        return list(range(1, len(text) + 1))


class TrainingPreflight(unittest.TestCase):
    def test_offline_install_rejects_bad_artifacts(self):
        import hashlib
        with tempfile.TemporaryDirectory(prefix="exp004-wheels-") as temp:
            input_root = Path(temp)
            wheels = input_root / "exp004-wheelhouse"
            wheels.mkdir()
            wheel = wheels / "test.whl"
            wheel.write_bytes(b"offline fixture")
            manifest = {"python": ".".join(map(str, sys.version_info[:3])),
                        "g4kit_commit": train.G4KIT_COMMIT,
                        "wheels": {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}}
            (wheels / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(train, "Path", lambda p: input_root if p == "/kaggle/input" else Path(p)), \
                    patch.object(train.subprocess, "run") as run:
                train.install_dependencies()
                install = run.call_args_list[-1].args[0]
                self.assertIn("--no-index", install)
                self.assertIn("--no-deps", install)
                wheel.write_bytes(b"tampered fixture")
                with self.assertRaisesRegex(RuntimeError, "hash mismatch"):
                    train.install_dependencies()
                manifest["python"] = "0.0.0"
                (wheels / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "Python mismatch"):
                    train.install_dependencies()

    def test_mask_and_empty_boundaries(self):
        tok = TokenizerStub()
        row = train.make_rows([{"segments": [["abc", 0], ["de", 1]]}], tok)[0]
        self.assertEqual(row["labels"], [-100, -100, -100, 1, 2])
        for records in ([], [{"segments": [["abc", 0]]}],
                        [{"segments": [["x" * (train.MAX_SEQUENCE_LENGTH + 1), 1]]}]):
            with self.subTest(records=str(records)[:50]), self.assertRaises(RuntimeError):
                train.make_rows(records, tok)

    def test_real_split_is_disjoint_and_nonempty(self):
        folder = ROOT / "outputs/kernel-v5/exp004/rendered"
        records = {name: [json.loads(line) for line in (folder / f"{name}.jsonl").read_text(
            encoding="utf-8").splitlines() if line.strip()] for name in ("train", "valid")}
        train_ids = {x["instance_id"] for x in records["train"]}
        valid_ids = {x["instance_id"] for x in records["valid"]}
        self.assertTrue(train_ids and valid_ids)
        self.assertFalse(train_ids & valid_ids)
        print(f"SPLIT_PASS train_windows={len(records['train'])} valid_windows={len(records['valid'])}")

    def test_language_only_lora_backward_export_and_reload(self):
        import torch
        from peft import PeftModel, LoraConfig, get_peft_model
        from transformers import Gemma4Config, Gemma4TextConfig, Gemma4VisionConfig
        from transformers import AutoModelForImageTextToText
        from gemma4_swe_kit.lora.check_peft import check

        torch.set_num_threads(2)
        torch.manual_seed(1)
        config = Gemma4Config(
            text_config=Gemma4TextConfig(
                vocab_size=128, hidden_size=32, intermediate_size=64,
                num_hidden_layers=2, num_attention_heads=2, num_key_value_heads=1,
                head_dim=16, global_head_dim=16, max_position_embeddings=128,
                vocab_size_per_layer_input=128, hidden_size_per_layer_input=8,
                sliding_window=32, layer_types=["sliding_attention", "full_attention"]),
            vision_config=Gemma4VisionConfig(
                hidden_size=32, intermediate_size=64, num_hidden_layers=1,
                num_attention_heads=2, num_key_value_heads=2, head_dim=16,
                position_embedding_size=16, patch_size=4),
            audio_config=None, image_token_id=120, boi_token_id=121, eoi_token_id=122)
        config._attn_implementation = "sdpa"

        # Reproduce the original failure, then verify the actual training helper.
        with self.assertRaisesRegex(ValueError, "Gemma4ClippableLinear"):
            get_peft_model(AutoModelForImageTextToText.from_config(config), LoraConfig(
                r=train.RANK, target_modules=["q_proj", "o_proj"],
                layers_to_transform=[0, 1], layers_pattern="layers", task_type="CAUSAL_LM"))
        base = AutoModelForImageTextToText.from_config(config)
        base_state = {k: v.detach().clone() for k, v in base.state_dict().items()}
        base.config.use_cache = False
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        base.enable_input_require_grads()
        model = train.attach_lora(base)
        names = [name for name, p in model.named_parameters() if p.requires_grad]
        self.assertTrue(names)
        self.assertTrue(all("language_model.layers." in n and "lora_" in n for n in names))
        ids = torch.tensor([[2, 10, 11, 12, 13, 1]])
        labels = ids.clone()
        labels[:, :2] = -100
        # Sparse output projection must preserve both the masked loss and gradients.
        model.eval()
        full_loss = model(input_ids=ids, labels=labels).loss
        full_loss.backward()
        full_gradients = {n: p.grad.clone() for n, p in model.named_parameters() if p.requires_grad}
        model.zero_grad(set_to_none=True)
        sparse_loss = train.supervised_loss(model, {"input_ids": ids, "labels": labels})
        sparse_loss.backward()
        self.assertTrue(torch.allclose(full_loss, sparse_loss, atol=1e-6, rtol=1e-6))
        for name, parameter in model.named_parameters():
            if parameter.requires_grad:
                self.assertTrue(torch.allclose(full_gradients[name], parameter.grad, atol=1e-6, rtol=1e-5), name)
        model.zero_grad(set_to_none=True)
        with self.assertRaisesRegex(RuntimeError, "No supervised"):
            train.supervised_loss(model, {"input_ids": ids, "labels": torch.full_like(labels, -100)})
        with self.assertRaisesRegex(RuntimeError, "one sequence"):
            train.supervised_loss(model, {"input_ids": ids.repeat(2, 1), "labels": labels.repeat(2, 1)})
        print(f"MASKED_LOSS_EQUIVALENCE_PASS full={float(full_loss.detach()):.8f} sparse={float(sparse_loss.detach()):.8f}")
        optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=0.01)
        for _ in range(2):
            model.train()
            loss = train.supervised_loss(model, {"input_ids": ids, "labels": labels})
            self.assertTrue(torch.isfinite(loss))
            loss.backward()
            self.assertTrue(any(p.grad is not None and p.grad.abs().sum() > 0
                                for p in model.parameters() if p.requires_grad))
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
        model.eval()
        with torch.no_grad():
            adapted = model(input_ids=ids).logits
            with model.disable_adapter():
                original = model(input_ids=ids).logits
        delta = float((adapted - original).abs().max())
        self.assertGreater(delta, 0)

        with tempfile.TemporaryDirectory(prefix="exp004-preflight-") as folder:
            folder = Path(folder)
            model.save_pretrained(folder / "adapter", safe_serialization=True)
            config.save_pretrained(folder / "base")
            self.assertTrue(check(folder / "adapter", folder / "base", "q_proj,o_proj", "0-1"))
            fresh = AutoModelForImageTextToText.from_config(config)
            fresh.load_state_dict(base_state)
            reloaded = PeftModel.from_pretrained(fresh, folder / "adapter")
            reloaded.eval()
            with torch.no_grad():
                reload_delta = float((adapted - reloaded(input_ids=ids).logits).abs().max())
            self.assertLess(reload_delta, 1e-5)
        print(f"LORA_PASS trainable_tensors={len(names)} logit_delta={delta:.6f} reload_error={reload_delta:.8f}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
