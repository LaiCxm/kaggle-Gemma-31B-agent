"""Actual CPU LoRA/AdamW round-trip and interrupted-checkpoint tests."""
import copy
import json
from pathlib import Path
import random
import tempfile
import unittest

import checkpoint as ckpt
import test_pipeline as parent_tests
pipeline=parent_tests.pipeline


class Checkpoints(unittest.TestCase):
    @staticmethod
    def tiny():
        import torch
        from peft import LoraConfig,get_peft_model
        base=parent_tests.PipelineTests.tiny_model()
        model=get_peft_model(base,LoraConfig(r=2,lora_alpha=2,lora_dropout=.1,
            target_modules=['model.language_model.layers.0.mlp.up_proj'],task_type='CAUSAL_LM'))
        optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=2e-5,weight_decay=0.)
        return model,optimizer

    @staticmethod
    def rows():
        return [dict(instance_id='a',sample_id='a:1',step=1,input_ids=[2,10,11,12,13,1],prompt_length=3),
                dict(instance_id='b',sample_id='b:1',step=1,input_ids=[2,12,11,13,10,1],prompt_length=3)]

    @staticmethod
    def update(model,optimizer,row):
        optimizer.zero_grad(set_to_none=True)
        loss=model(**pipeline.batch(row,__import__('torch'),'cpu')).loss
        loss.backward();optimizer.step();return float(loss.detach())

    def test_actual_adapter_adamw_rng_resume_matches_uninterrupted(self):
        import torch
        torch.set_num_threads(2);torch.manual_seed(41);random.seed(41)
        model,opt=self.tiny();rows=self.rows();config=dict(seed=3,epochs=5)
        progress=ckpt.initial_progress();row=rows[ckpt.epoch_order(2,3,0)[0]]
        ckpt.advance(progress,row,self.update(model,opt,row),config,2)
        ckpt.validate_progress(progress,rows,config)
        with tempfile.TemporaryDirectory() as directory:
            saved=ckpt.save_checkpoint(directory,model,opt,progress,'same',torch)
            next_row=rows[ckpt.epoch_order(2,3,0)[1]]
            expected_loss=self.update(model,opt,next_row)
            expected={n:p.detach().clone() for n,p in model.named_parameters() if p.requires_grad}
            expected_random=random.random();expected_torch=torch.rand(3)
            # Recreate the same frozen base; LoRA/optimizer/RNG must come from disk.
            torch.manual_seed(41)
            restored,new_opt=self.tiny()
            state=ckpt.load_checkpoint(saved,restored,new_opt,'same',rows,config,torch)
            self.assertEqual(state['progress']['updates'],1)
            self.assertEqual(state['progress']['position'],1)
            ckpt.restore_rng(state,torch)
            actual_loss=self.update(restored,new_opt,next_row)
            self.assertEqual(actual_loss,expected_loss)
            for n,p in restored.named_parameters():
                if p.requires_grad:self.assertTrue(torch.equal(p,expected[n]),n)
            self.assertEqual(random.random(),expected_random)
            self.assertTrue(torch.equal(torch.rand(3),expected_torch))
            self.assertTrue(all(int(s['step'])==2 for s in new_opt.state.values()))

    def test_incomplete_corrupt_and_mismatched_resume_fail_closed(self):
        import torch
        model,opt=self.tiny();progress=ckpt.initial_progress()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first=ckpt.save_checkpoint(root,model,opt,progress,'same',torch)
            incomplete=root/'checkpoint-000005.writing-test';incomplete.mkdir();(incomplete/'checkpoint.json').write_text('{}')
            log=lambda *args,**kwargs:None
            self.assertEqual(ckpt.find_checkpoint([root],'same',True,log),first)
            with self.assertRaises(RuntimeError):ckpt.find_checkpoint([root],'wrong',True,log)
            (first/'training-state.pt').write_bytes(b'broken')
            with self.assertRaises(RuntimeError):ckpt.inspect(first,'same')
            with self.assertRaises(RuntimeError):ckpt.find_checkpoint([root],'same',True,log)
            self.assertIsNone(ckpt.find_checkpoint([root],'same',False,log))

    def test_only_two_committed_checkpoints_kept_and_previous_survives_write_failure(self):
        import torch
        from unittest.mock import patch
        model,opt=self.tiny()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for i in range(3):
                progress=ckpt.initial_progress();progress['updates']=i
                ckpt.save_checkpoint(root,model,opt,progress,'same',torch)
            self.assertFalse((root/'checkpoint-000000').exists())
            previous=ckpt.inspect(root/'checkpoint-000002','same')
            progress['updates']=3
            with patch.object(model,'save_pretrained',side_effect=OSError('simulated disk full')):
                with self.assertRaises(OSError):ckpt.save_checkpoint(root,model,opt,progress,'same',torch)
            self.assertFalse((root/'checkpoint-000003').exists())
            self.assertEqual(ckpt.inspect(root/'checkpoint-000002','same'),previous)

    def test_epoch_cursor_prevents_duplicate_or_missing_samples(self):
        rows=self.rows();config=dict(seed=4,epochs=5);progress=ckpt.initial_progress()
        for e in range(5):
            for index in ckpt.epoch_order(2,4,e):
                ckpt.advance(progress,rows[index],.5,config,2);ckpt.validate_progress(progress,rows,config)
        self.assertEqual(progress['updates'],10);self.assertEqual(progress['epoch'],5)
        self.assertEqual(progress['position'],0);self.assertEqual(len(progress['epoch_losses']),5)
        for key,value in [('position',1),('updates',9),('supervised',3)]:
            broken=copy.deepcopy(progress);broken[key]=value
            with self.assertRaises(RuntimeError):ckpt.validate_progress(broken,rows,config)

    def test_peak_samples_with_same_step_in_different_tasks_both_checked(self):
        rows=[dict(instance_id='a',step=1,input_ids=list(range(12)),prompt_length=11),
              dict(instance_id='b',step=1,input_ids=list(range(10)),prompt_length=2)]
        self.assertEqual(len(pipeline.memory_smoke_cases(rows)),2)


if __name__=='__main__':unittest.main(verbosity=2)
