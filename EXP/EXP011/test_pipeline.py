"""CPU-only checks; no checkpoint loading, CUDA execution or local model training."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("exp010_training",HERE/"train.py")
pipeline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.rows=[json.loads(s) for s in (HERE/"data/exp011-source.jsonl").read_text(encoding="utf-8").splitlines()]

    def test_real_task_structure(self):
        pipeline.validate_rows(self.rows)

    def test_reject_missing_step(self):
        with self.assertRaises(RuntimeError):
            pipeline.validate_rows(self.rows[:-1])

    def test_reject_broken_history(self):
        self.rows[3]["prompt"][0]["content"]="changed context"
        with self.assertRaises(RuntimeError):
            pipeline.validate_rows(self.rows)

    def test_reject_invalid_edit_arguments(self):
        target=self.rows[4]["completion"][0]["tool_calls"][0]["function"]
        target["arguments"]='{"filepath":"fastapi/dependencies/models.py"}'
        with self.assertRaises(Exception):
            pipeline.validate_rows(self.rows)

    def test_target_token_mask(self):
        import torch
        value=pipeline.batch(dict(input_ids=[10,11,12,13,14],prompt_length=3),torch,"cpu")
        self.assertEqual(value["labels"].tolist(),[[-100,-100,-100,13,14]])
        self.assertEqual(value["input_ids"].tolist(),[[10,11,12,13,14]])

    def test_five_epochs_and_frozen_data_hash(self):
        config=json.loads((HERE/"config/child-exp000.json").read_text())
        self.assertEqual(config["epochs"],5)
        self.assertEqual(config["dataset_sha256"],pipeline.sha(HERE/"data/exp011-source.jsonl"))

    def test_hardware_and_base_model(self):
        config=json.loads((HERE/"kernel/kernel-metadata.json").read_text())
        self.assertTrue(config["enable_gpu"])
        self.assertEqual(config["machine_shape"],"NvidiaL4")
        self.assertIn("31b",config["model_sources"][0])
        self.assertNotIn("e4b",config["model_sources"][0])

    def test_reject_recursive_or_incomplete_placement(self):
        valid={"model.layers."+str(i):i for i in range(4)}
        pipeline.validate_device_map(valid)
        for invalid in [{}, {"":0,**valid}, {**valid,"model":0},
                        {**valid,"lm_head":"cpu"}, {**valid,"lm_head":"disk"},
                        {"model.layers.0":0}]:
            with self.subTest(placement=invalid), self.assertRaises(RuntimeError):
                pipeline.validate_device_map(invalid)

    @staticmethod
    def tiny_model(layers=2, empty=False):
        import torch
        from contextlib import nullcontext
        from accelerate import init_empty_weights
        from transformers import Gemma4Config, Gemma4TextConfig, Gemma4VisionConfig, AutoModelForImageTextToText
        config=Gemma4Config(text_config=Gemma4TextConfig(
            vocab_size=128,hidden_size=32,intermediate_size=64,num_hidden_layers=layers,
            num_attention_heads=2,num_key_value_heads=1,head_dim=16,global_head_dim=16,
            max_position_embeddings=128,hidden_size_per_layer_input=0,sliding_window=32,
            layer_types=['sliding_attention','full_attention']*(layers//2)),
            vision_config=Gemma4VisionConfig(hidden_size=32,intermediate_size=64,
                num_hidden_layers=1,num_attention_heads=2,num_key_value_heads=2,
                head_dim=16,position_embedding_size=16,patch_size=4),
            audio_config=None,image_token_id=120,boi_token_id=121,eoi_token_id=122)
        with init_empty_weights() if empty else nullcontext():
            model=AutoModelForImageTextToText.from_config(config,attn_implementation='sdpa',
                dtype=torch.bfloat16 if empty else torch.float32)
        model.tie_weights()
        return model

    def test_real_balancer_preserves_shards_and_tied_embeddings(self):
        # No checkpoint or CUDA allocation: only a tiny meta architecture and
        # simulated device capacities exercise the pinned Transformers balancer.
        from transformers.integrations import accelerate as integration
        model=self.tiny_model(layers=12,empty=True)
        self.assertTrue(all(p.device.type=='meta' for p in model.parameters()))
        sizes,_=integration.compute_module_sizes(model)
        capacity=int(sizes['']*.4)
        options=pipeline.MODEL_PLACEMENT
        self.assertEqual(options['max_memory'],{i:'17GiB' for i in range(4)})
        with patch.object(integration,'get_max_memory',side_effect=lambda value:dict(value)):
            devices=integration._get_device_map(model,options['device_map'],
                {i:capacity for i in options['max_memory']},None)
        pipeline.validate_device_map(devices)
        self.assertEqual(devices['lm_head'],devices['model.language_model.embed_tokens'])
        self.assertTrue(all('model.language_model.layers.'+str(i) in devices for i in range(12)))

    def test_sparse_loss_and_checkpointed_lora_backward_on_cpu(self):
        import torch
        from peft import LoraConfig, get_peft_model
        torch.set_num_threads(2)
        torch.manual_seed(7)
        base=self.tiny_model().to(torch.bfloat16)
        pipeline.transfer_hooks(base,'model.language_model',torch)
        base.config.use_cache=False
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
        base.enable_input_require_grads()
        targets=[name for name,module in base.named_modules()
                 if name.startswith('model.language_model.layers.')
                 and isinstance(module,torch.nn.Linear)
                 and name.rsplit('.',1)[-1] in ['q_proj','k_proj','v_proj','o_proj','gate_proj','up_proj','down_proj']]
        model=get_peft_model(base,LoraConfig(r=2,lora_alpha=2,target_modules=targets,
            lora_dropout=0.,bias='none',task_type='CAUSAL_LM'))
        row=dict(input_ids=[2,10,11,12,13,1],prompt_length=3)
        model.eval()
        with torch.autocast(device_type='cpu',dtype=torch.bfloat16):
            dense=model(**pipeline.batch(row,torch,'cpu')).loss
        sparse=pipeline.loss_for(model,row,torch,'cpu')
        self.assertTrue(torch.allclose(dense,sparse,atol=1e-6))
        model.train()
        sparse=pipeline.loss_for(model,row,torch,'cpu')
        sparse.backward()
        self.assertTrue(any(p.grad is not None and p.grad.abs().sum().item()>0
                            for p in model.parameters() if p.requires_grad))
        self.assertFalse(any(p.grad is not None for p in model.parameters() if not p.requires_grad))

    def test_bf16_forward_keeps_fp32_adapter_weights_and_gradients(self):
        import torch
        from peft import LoraConfig, get_peft_model
        torch.set_num_threads(2)
        base=self.tiny_model().to(torch.bfloat16)
        model=get_peft_model(base,LoraConfig(r=8,lora_alpha=4,lora_dropout=0.,
            target_modules=['model.language_model.layers.0.mlp.up_proj'],task_type='CAUSAL_LM'))
        layer=model.get_submodule('base_model.model.model.language_model.layers.0.mlp.up_proj')
        observed=[]
        handle=layer.lora_B['default'].register_forward_hook(
            lambda module,args,output:observed.append(output.dtype))
        with torch.no_grad():
            layer(torch.randn(1,8,32,dtype=torch.bfloat16))
        self.assertEqual(observed.pop(),torch.float32)
        row=dict(input_ids=[2,10,11,12,13,1],prompt_length=3)
        loss=pipeline.loss_for(model,row,torch,'cpu')
        self.assertTrue(torch.isfinite(loss))
        self.assertTrue(observed and set(observed)=={torch.bfloat16})
        handle.remove()
        loss.backward()
        trainable=[p for p in model.parameters() if p.requires_grad]
        self.assertTrue(all(p.dtype==torch.float32 for p in trainable))
        self.assertTrue(all(p.grad is not None and p.grad.dtype==torch.float32
                            and torch.isfinite(p.grad).all() for p in trainable))
        optimizer=torch.optim.AdamW(trainable,lr=2e-5)
        optimizer.step()
        self.assertTrue(all(torch.isfinite(p).all() for p in trainable))
        self.assertTrue(all(state['exp_avg'].dtype==torch.float32
                            and state['exp_avg_sq'].dtype==torch.float32
                            for state in optimizer.state.values()))

    def test_memory_smoke_checks_both_sequence_and_target_peaks(self):
        rows=[dict(step=1,input_ids=list(range(12)),prompt_length=11),
              dict(step=2,input_ids=list(range(10)),prompt_length=2)]
        cases=pipeline.memory_smoke_cases(rows)
        self.assertEqual([(event,row['step']) for event,row in cases],
            [('LONGEST_SAMPLE_BACKWARD_OK',1),('MOST_TARGETS_BACKWARD_OK',2)])
        cases=pipeline.memory_smoke_cases(rows[:1])
        self.assertEqual(len(cases),1)

    def test_checkpoint_recompute_keeps_lora_input_bf16_and_restores_flags(self):
        import torch
        from peft import LoraConfig, get_peft_model
        torch.set_num_threads(2)
        torch.manual_seed(7)
        base=self.tiny_model().to(torch.bfloat16)
        base.config.use_cache=False
        base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
        base.enable_input_require_grads()
        model=get_peft_model(base,LoraConfig(r=8,lora_alpha=4,lora_dropout=0.,
            target_modules=['model.language_model.layers.0.mlp.down_proj',
                            'model.language_model.layers.1.mlp.down_proj'],task_type='CAUSAL_LM'))
        layer=model.get_submodule('base_model.model.model.language_model.layers.0.mlp.down_proj')
        observed=[]
        handle=layer.lora_A['default'].register_forward_pre_hook(
            lambda module,args:observed.append(args[0].dtype))
        row=dict(input_ids=[2,10,11,12,13,1],prompt_length=3)
        model.train()
        # Reproduce v3: autocast alone does not stop PEFT's explicit FP32 copy.
        original=pipeline.loss_for(model,row,torch,'cpu')
        original.backward()
        self.assertGreaterEqual(len(observed),2)
        self.assertEqual(set(observed),{torch.float32})
        original_value=original.detach()
        reference={n:p.grad.clone() for n,p in model.named_parameters() if p.requires_grad}
        model.zero_grad(set_to_none=True)
        observed.clear()
        loss=pipeline.loss_and_backward(model,row,torch,'cpu')
        self.assertTrue(torch.allclose(loss,original_value,atol=1e-6))
        self.assertGreaterEqual(len(observed),2)
        self.assertEqual(set(observed),{torch.bfloat16})
        self.assertTrue(layer.cast_input_dtype_enabled)
        trainable=[p for p in model.parameters() if p.requires_grad]
        for name,p in model.named_parameters():
            if p.requires_grad:
                self.assertEqual(p.dtype,torch.float32)
                self.assertEqual(p.grad.dtype,torch.float32)
                self.assertTrue(torch.isfinite(p.grad).all())
                self.assertTrue(torch.allclose(p.grad,reference[name],atol=1e-6))
            else:
                self.assertIsNone(p.grad)
        self.assertTrue(any(p.grad.abs().sum()>0 for p in trainable))
        optimizer=torch.optim.AdamW(trainable,lr=2e-5)
        optimizer.step()
        self.assertTrue(all(torch.isfinite(p).all() for p in trainable))
        self.assertTrue(all(state['exp_avg'].dtype==torch.float32
            and state['exp_avg_sq'].dtype==torch.float32 for state in optimizer.state.values()))
        # Error exits must also restore PEFT's default casting policy.
        with patch.object(pipeline,'loss_for',return_value=torch.tensor(float('nan'))):
            with self.assertRaisesRegex(RuntimeError,'Nonfinite training loss'):
                pipeline.loss_and_backward(model,row,torch,'cpu')
        self.assertTrue(layer.cast_input_dtype_enabled)
        handle.remove()


if __name__=="__main__":
    unittest.main(verbosity=2)
