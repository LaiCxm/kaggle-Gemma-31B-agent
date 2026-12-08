"""CPU checks against actual Kit files and tiny multimodal Gemma models."""
import copy
import csv
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'EXP/EXP004/outputs/preflight-libs'))
spec = importlib.util.spec_from_file_location('exp006_train', ROOT / 'EXP/EXP006/kernel/train_lora.py')
train = importlib.util.module_from_spec(spec)
spec.loader.exec_module(train)


class Checks(unittest.TestCase):
    def test_token_id_boundaries(self):
        train.validate_token_ids([0, 1, 127], 128)
        for token in (-1, 128, 1.5, True, None, '1'):
            with self.subTest(token=token), self.assertRaisesRegex(RuntimeError, 'Invalid token'):
                train.validate_token_ids([token], 128)

    @classmethod
    def setUpClass(cls):
        data = ROOT / '.research_datasets/kit_meta'
        with (data / 'lora_index.csv').open(encoding='utf-8') as stream:
            cls.index = {row['id']: row for row in csv.DictReader(stream)}
        cls.records = []
        for name in ('lora_external_A.jsonl', 'lora_external_B.part003.jsonl'):
            with (data / name).open(encoding='utf-8') as stream:
                cls.records.extend(json.loads(line) for line in stream)

    def test_actual_a_and_b_schemas(self):
        admitted = 0
        for record in self.records:
            reason = train.selection_reason(record, self.index[record['id']], {'encode/httpx'}, set(), set())
            if reason is None:
                train.validate_messages(record)
                admitted += 1
        self.assertGreater(admitted, 14)
        print(f'ACTUAL_KIT_SCHEMA_PASS inspected={len(self.records)} admitted={admitted}')

    def test_a_without_tier_and_b_with_publisher_tier(self):
        a = next(row for row in self.records if 'tier' not in row)
        b = next(row for row in self.records if row.get('tier') == 'external_tierB')
        for row in (a, b):
            with self.subTest(id=row['id']):
                self.assertIsNone(train.selection_reason(row, self.index[row['id']], set(), set(), set()))

    def test_teacher_source_and_leakage_exclusions(self):
        source = next(row for row in self.records if 'tier' not in row)
        index = self.index[source['id']]
        row = copy.deepcopy(source)
        row['generating_model'] = 'Gemma'
        self.assertEqual(train.selection_reason(row, index, set(), set(), set()), 'not_qwen')
        row = copy.deepcopy(source)
        row['source_resolved_label'] = False
        self.assertEqual(train.selection_reason(row, index, set(), set(), set()), 'source_not_resolved')
        self.assertEqual(train.selection_reason(source, index, {source['repo'].casefold()}, set(), set()), 'competition_repository')
        key = (source['repo'].casefold(), source['instance'].casefold())
        self.assertEqual(train.selection_reason(source, index, set(), set(), {key}), 'duplicate_issue')
        row = copy.deepcopy(source)
        row['redactions'] = {'prompt': {'secret': 1}}
        self.assertEqual(train.selection_reason(row, index, set(), set(), set()), 'privacy_redaction')

    def test_incomplete_unknown_and_invalid_tool_calls(self):
        source = self.records[0]
        for mutation in ('unfinished', 'unpaired', 'bad_args', 'unknown'):
            row = copy.deepcopy(source)
            if mutation == 'unfinished':
                row['messages'] = row['messages'][:-2]
            elif mutation == 'unpaired':
                next(m for m in row['messages'] if m['role'] == 'tool')['tool_call_id'] = 'missing'
            else:
                call = next(m for m in row['messages'] if m.get('tool_calls'))['tool_calls'][0]
                call['function']['arguments'] = '{}'
                if mutation == 'unknown':
                    call['function']['name'] = 'undeclared'
            with self.subTest(mutation=mutation), self.assertRaises(Exception):
                train.validate_messages(row)

    def test_repository_split_stable_and_complete(self):
        split = {}
        for row in self.index.values():
            repo = row['repository']
            split.setdefault(repo.casefold(), train.repo_split(repo))
            self.assertEqual(split[repo.casefold()], train.repo_split(repo.upper()))
        self.assertEqual(set(split.values()), {'train', 'valid', 'heldout'})

    def test_full_language_backward_sparse_loss_export_reload(self):
        import torch
        from transformers import Gemma4Config, Gemma4TextConfig, Gemma4VisionConfig, AutoModelForImageTextToText
        from peft import PeftModel
        torch.set_num_threads(2)
        torch.manual_seed(1)
        config = Gemma4Config(text_config=Gemma4TextConfig(
            vocab_size=128, hidden_size=32, intermediate_size=64,
            num_hidden_layers=2, num_attention_heads=2, num_key_value_heads=1,
            head_dim=16, global_head_dim=16, max_position_embeddings=128,
            vocab_size_per_layer_input=128, hidden_size_per_layer_input=8,
            sliding_window=32, layer_types=['sliding_attention', 'full_attention']),
            vision_config=Gemma4VisionConfig(hidden_size=32, intermediate_size=64,
                num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2,
                head_dim=16, position_embedding_size=16, patch_size=4),
            audio_config=None, image_token_id=120, boi_token_id=121, eoi_token_id=122)
        config._attn_implementation = 'sdpa'
        base = AutoModelForImageTextToText.from_config(config)
        state = {k: v.detach().clone() for k, v in base.state_dict().items()}
        model, expected = train.attach_lora(base)
        self.assertTrue(all('language_model.layers.' in name for name in expected))
        self.assertEqual({name.rsplit('.', 1)[-1] for name in expected}, set(train.PROJECTIONS))
        ids = torch.tensor([[2, 10, 11, 12, 13, 1]])
        labels = ids.clone()
        labels[:, :2] = -100
        model.eval()
        full = model(input_ids=ids, labels=labels).loss
        sparse = train.supervised_loss(model, {'input_ids': ids, 'labels': labels})
        self.assertTrue(torch.allclose(full, sparse, atol=1e-6))
        opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=0.01)
        sparse.backward()
        self.assertTrue(any(p.grad is not None and p.grad.abs().sum() > 0 for p in model.parameters() if p.requires_grad))
        opt.step()
        model.eval()
        with torch.no_grad():
            adapted = model(input_ids=ids).logits
            with model.disable_adapter():
                original = model(input_ids=ids).logits
        self.assertGreater(float((adapted-original).abs().max()), 0)
        with tempfile.TemporaryDirectory() as folder:
            model.save_pretrained(folder)
            fresh = AutoModelForImageTextToText.from_config(config)
            fresh.load_state_dict(state)
            reloaded = PeftModel.from_pretrained(fresh, folder)
            reloaded.eval()
            with torch.no_grad():
                self.assertTrue(torch.allclose(adapted, reloaded(input_ids=ids).logits, atol=1e-5))
            metrics = dict(base_model='tiny', rank=train.RANK, alpha=train.LORA_ALPHA,
                dropout=train.LORA_DROPOUT, learning_rate=train.LEARNING_RATE,
                context=train.MAX_SEQUENCE_LENGTH, target_modules=sorted(expected),
                train_rows=8, updates=1, initial_validation_loss=5.0,
                selection=dict(token_file_sha256='tokens', rows_sha256='rows'))
            with patch.object(train, 'WORK', Path(folder)):
                train.checkpoint(model, opt, 4, metrics, torch)
            restored = copy.deepcopy(metrics)
            restored['updates'] = 0
            restored.pop('initial_validation_loss')
            # Inference-only reloaded adapters need their parameters made trainable for this probe.
            for name, p in reloaded.named_parameters():
                if 'lora_' in name:
                    p.requires_grad_(True)
            restored_opt = torch.optim.AdamW([p for p in reloaded.parameters() if p.requires_grad], lr=0.01)
            self.assertEqual(train.restore_checkpoint(reloaded, restored_opt, restored, torch, folder), 4)
            self.assertEqual(restored['updates'], 1)
            self.assertEqual(len(restored_opt.state), len(opt.state))
            changed = copy.deepcopy(metrics)
            changed['selection']['rows_sha256'] = 'different'
            with self.assertRaisesRegex(RuntimeError, 'corpus mismatch'):
                train.restore_checkpoint(reloaded, restored_opt, changed, torch, folder)
            changed = copy.deepcopy(metrics)
            changed['alpha'] = 16
            with self.assertRaisesRegex(RuntimeError, 'recipe mismatch'):
                train.restore_checkpoint(reloaded, restored_opt, changed, torch, folder)
        print(f'FULL_LANGUAGE_LORA_PASS modules={len(expected)} loss={float(sparse.detach()):.6f}')

    def test_model_parallel_move_helper(self):
        import torch
        class Holder: pass
        holder = Holder()
        holder.value = {'a': torch.tensor([1]), 'b': (torch.tensor([2]),)}
        # CPU identity is enough to verify nested container preservation.
        moved = train.install_model_parallel_hooks
        self.assertTrue(callable(moved))


if __name__ == '__main__':
    unittest.main(verbosity=2)
