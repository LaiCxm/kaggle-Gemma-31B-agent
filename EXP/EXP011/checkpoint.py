"""Atomic adapter/AdamW/RNG checkpoints for the fixed five-epoch run."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import random
import re
import shutil
import time


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(8*1024**2),b''):h.update(block)
    return h.hexdigest()


def fingerprint(config, report):
    settings={k:v for k,v in config.items() if k not in {
        'mode','checkpoint_every_updates','run_time_seconds','resume_required'}}
    settings['rendering']={k:report[k] for k in ['dataset_sha256','config_sha256','tokenizer_sha256','template_sha256']}
    return hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()


def epoch_order(count,seed,epoch):
    indices=list(range(count));random.Random(seed+epoch).shuffle(indices);return indices


def initial_progress():
    return dict(updates=0,epoch=0,position=0,weighted_loss=0.,supervised=0,epoch_losses=[],history=[])


def advance(progress, row, value, config, count):
    if not math.isfinite(value):raise RuntimeError('Nonfinite checkpoint loss')
    targets=len(row['input_ids'])-row['prompt_length']
    progress['updates']+=1;progress['position']+=1
    progress['weighted_loss']+=value*targets;progress['supervised']+=targets
    entry=dict(epoch=progress['epoch']+1,update=progress['updates'],instance_id=row['instance_id'],
               step=row['step'],sample_id=row['sample_id'],loss=value,target_tokens=targets)
    progress['history'].append(entry)
    if progress['position']==count:
        progress['epoch_losses'].append(progress['weighted_loss']/progress['supervised'])
        progress.update(epoch=progress['epoch']+1,position=0,weighted_loss=0.,supervised=0)
    return entry


def validate_progress(progress, rows, config):
    n=len(rows);e=progress['epoch'];pos=progress['position'];u=progress['updates']
    if not (0<=e<=config['epochs'] and 0<=pos<n and (e<config['epochs'] or pos==0)):
        raise RuntimeError('Invalid epoch cursor')
    if u!=e*n+pos or len(progress['history'])!=u or len(progress['epoch_losses'])!=e:
        raise RuntimeError('Checkpoint cursor/history mismatch')
    expected=[rows[i]['sample_id'] for epoch in range(e+1) for i in epoch_order(n,config['seed'],epoch)][:u]
    if [h['sample_id'] for h in progress['history']]!=expected:
        raise RuntimeError('Checkpoint sample order mismatch')
    if [h['update'] for h in progress['history']]!=list(range(1,u+1)):
        raise RuntimeError('Checkpoint update sequence mismatch')
    if any(not math.isfinite(h['loss']) for h in progress['history']):
        raise RuntimeError('Checkpoint contains nonfinite loss')
    current=progress['history'][e*n:]
    if progress['supervised']!=sum(h['target_tokens'] for h in current):
        raise RuntimeError('Checkpoint supervised count mismatch')
    if not math.isclose(progress['weighted_loss'],sum(h['loss']*h['target_tokens'] for h in current),rel_tol=1e-12,abs_tol=1e-8):
        raise RuntimeError('Checkpoint epoch loss accumulator mismatch')


def cpu_tree(value, torch):
    if torch.is_tensor(value):return value.detach().cpu()
    if isinstance(value,dict):return {k:cpu_tree(v,torch) for k,v in value.items()}
    if isinstance(value,list):return [cpu_tree(v,torch) for v in value]
    if isinstance(value,tuple):return tuple(cpu_tree(v,torch) for v in value)
    return value


def inspect(directory, expected):
    directory=Path(directory)
    if not re.fullmatch(r'checkpoint-\d{6}',directory.name):raise RuntimeError('Uncommitted checkpoint directory')
    meta=json.loads((directory/'checkpoint.json').read_text())
    if meta['fingerprint']!=expected:raise RuntimeError('Checkpoint training fingerprint mismatch')
    required={'adapter/adapter_model.safetensors','adapter/adapter_config.json','training-state.pt'}
    if not required<=set(meta['files']):raise RuntimeError('Incomplete checkpoint file list')
    for name,digest in meta['files'].items():
        file=(directory/name).resolve();file.relative_to(directory.resolve())
        if not file.is_file() or sha(file)!=digest:raise RuntimeError('Checkpoint missing/corrupt file: '+name)
    if directory.name!=f"checkpoint-{meta['updates']:06d}":raise RuntimeError('Checkpoint directory/update mismatch')
    return meta


def find_checkpoint(roots, expected, required, log):
    valid=[];rejected=[]
    for root in roots:
        if not Path(root).is_dir():continue
        for marker in Path(root).rglob('checkpoint.json'):
            if not re.fullmatch(r'checkpoint-\d{6}',marker.parent.name):continue
            try:
                meta=inspect(marker.parent,expected);valid.append((meta['updates'],marker.parent,meta))
            except Exception as error:rejected.append(dict(path=str(marker.parent),reason=str(error)))
    if rejected:log('CHECKPOINTS_REJECTED',items=rejected)
    if not valid:
        if required:raise RuntimeError('Resume required, but no intact matching checkpoint is mounted')
        return None
    valid.sort(key=lambda item:item[0],reverse=True)
    chosen=valid[0]
    if any(meta['files']!=chosen[2]['files'] for update,path,meta in valid if update==chosen[0]):
        raise RuntimeError('Conflicting checkpoint states at the same update')
    return chosen[1]


def save_checkpoint(root,model,optimizer,progress,expected,torch):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    final=root/f"checkpoint-{progress['updates']:06d}"
    if final.exists():inspect(final,expected);return final
    temporary=root/(final.name+'.writing-'+str(time.time_ns()));temporary.mkdir()
    model.save_pretrained(temporary/'adapter',safe_serialization=True)
    state=dict(optimizer=cpu_tree(optimizer.state_dict(),torch),progress=progress,
               python_rng=random.getstate(),torch_rng=torch.get_rng_state(),
               cuda_rng=torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [])
    torch.save(state,temporary/'training-state.pt')
    del state
    files={p.relative_to(temporary).as_posix():sha(p) for p in temporary.rglob('*') if p.is_file()}
    meta=dict(fingerprint=expected,updates=progress['updates'],epoch=progress['epoch'],position=progress['position'],files=files)
    (temporary/'checkpoint.json').write_text(json.dumps(meta,indent=2)+'\n')
    temporary.rename(final)
    inspect(final,expected)
    # Only committed checkpoints under this run's output root are pruned.
    committed=sorted((p for p in root.iterdir() if p.is_dir() and re.fullmatch(r'checkpoint-\d{6}',p.name)),reverse=True)
    for old in committed[2:]:
        old.resolve().relative_to(root.resolve());shutil.rmtree(old)
    return final


def load_checkpoint(directory, model, optimizer, expected, rows, config, torch):
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    from safetensors.torch import load_file
    directory=Path(directory);meta=inspect(directory,expected)
    weights=load_file(directory/'adapter/adapter_model.safetensors',device='cpu')
    target=get_peft_model_state_dict(model)
    if set(weights)!=set(target) or any(weights[k].shape!=target[k].shape for k in target):
        raise RuntimeError('Checkpoint adapter structure mismatch')
    if any(not torch.isfinite(t).all() for t in weights.values()):raise RuntimeError('Nonfinite checkpoint adapter')
    set_peft_model_state_dict(model,weights);del weights,target
    state=torch.load(directory/'training-state.pt',map_location='cpu',weights_only=True)
    if meta['updates']!=state['progress']['updates']:raise RuntimeError('Checkpoint update metadata mismatch')
    validate_progress(state['progress'],rows,config)
    optimizer.load_state_dict(state.pop('optimizer'))
    return state


def restore_rng(state,torch):
    random.setstate(state['python_rng']);torch.set_rng_state(state['torch_rng'])
    if state['cuda_rng']:
        if len(state['cuda_rng'])!=torch.cuda.device_count():raise RuntimeError('Checkpoint GPU RNG count mismatch')
        torch.cuda.set_rng_state_all(state['cuda_rng'])
