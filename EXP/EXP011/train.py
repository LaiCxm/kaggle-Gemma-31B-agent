"""Thirteen public-task, five-epoch Gemma 31B LoRA pipeline; GPU work is Kaggle-only."""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time

WORK = Path("/kaggle/working/exp011")
INPUT = Path("/kaggle/input")
START = time.monotonic()
MODEL_PLACEMENT = dict(device_map="balanced", max_memory={i: "17GiB" for i in range(4)})
STOP_REQUESTED = False


def log(event, **values):
    data = dict(event=event, elapsed_seconds=round(time.monotonic()-START, 2))
    data.update(values)
    print(json.dumps(data, ensure_ascii=False), flush=True)


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8*1024**2), b""):
            result.update(block)
    return result.hexdigest()


def unique(name):
    matches = list(INPUT.rglob(name))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {name}, found {len(matches)}")
    return matches[0]


def dependencies():
    wheels = unique("exp004-wheelhouse")
    manifest = json.loads((wheels/"manifest.json").read_text())
    if not manifest["python"].startswith(f"{sys.version_info.major}.{sys.version_info.minor}."):
        raise RuntimeError("Offline dependencies Python version mismatch")
    for name, expected in manifest["wheels"].items():
        if sha(wheels/name) != expected:
            raise RuntimeError("Dependency hash mismatch: " + name)
    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "torchao"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-index", "--no-deps",
                    *[str(wheels/name) for name in sorted(manifest["wheels"])]], check=True)
    log("DEPENDENCIES_READY", versions=manifest["versions"])


def model_path(config):
    candidates = [p.parent for p in INPUT.rglob("config.json")
                  if config["model_slug"] in str(p).lower()]
    if len(candidates) != 1:
        raise RuntimeError(f"Expected exactly one 31B model directory, found {len(candidates)}")
    return candidates[0]


def normalize(messages):
    result = copy.deepcopy(messages)
    for message in result:
        for call in message.get("tool_calls") or []:
            args = call["function"]["arguments"]
            if isinstance(args, str):
                call["function"]["arguments"] = json.loads(args)
        if isinstance(message.get("content"), str):
            message["content"] = [{"type": "text", "text": message["content"]}]
    return result


def validate_rows(rows, config=None):
    from jsonschema import Draft7Validator
    if config is None:
        config = json.loads((Path(__file__).parent/"config/child-exp000.json").read_text())
    expected = config["sample_counts"]
    if len(rows) != sum(expected.values()) or {r["instance_id"] for r in rows} != set(expected):
        raise RuntimeError("Expected exactly the selected 13 tasks and 94 assistant turns")
    cursor = 0
    for iid in config["instance_ids"]:
        group = rows[cursor:cursor+expected[iid]]
        cursor += len(group)
        if any(r["instance_id"] != iid for r in group) or [r["step"] for r in group] != list(range(1,expected[iid]+1)):
            raise RuntimeError("Task steps are missing, duplicated or out of order")
        pending_id = None
        for index,row in enumerate(group):
            schema = {t["function"]["name"]: Draft7Validator(t["function"]["parameters"]) for t in row["tools"]}
            if len(row["completion"]) != 1 or row["completion"][0]["role"] != "assistant":
                raise RuntimeError("Each row must target exactly one assistant turn")
            target = row["completion"][0]
            calls = target.get("tool_calls") or []
            if len(calls) != 1:
                raise RuntimeError("Expected exactly one supervised tool call per turn")
            call = calls[0]
            schema[call["function"]["name"]].validate(json.loads(call["function"]["arguments"]))
            if index:
                if row["prompt"][:-1] != group[index-1]["prompt"] + group[index-1]["completion"]:
                    raise RuntimeError("Consecutive task histories are not prefix-compatible")
                observation = row["prompt"][-1]
                if observation["role"] != "tool" or observation["tool_call_id"] != pending_id:
                    raise RuntimeError("Missing or mismatched tool response between task steps")
            pending_id = call["id"]
        if group[-1]["completion"][0]["tool_calls"][0]["function"]["name"] != "submit_patch":
            raise RuntimeError("Each task must end by submitting its patch")


def prepare(config):
    from transformers import AutoConfig, AutoTokenizer
    source = model_path(config)
    raw_path = Path("/kaggle/working/train.jsonl")
    if not raw_path.exists():
        raw_path = unique("exp011-source.jsonl")
    if sha(raw_path) != config["dataset_sha256"]:
        raise RuntimeError("Training data hash mismatch")
    rows = [json.loads(s) for s in raw_path.read_text(encoding="utf-8").splitlines() if s.strip()]
    validate_rows(rows, config)
    tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True)
    architecture = AutoConfig.from_pretrained(source, local_files_only=True)
    architecture_data = architecture.to_dict()
    save(WORK/"model-config.json", architecture_data)
    save(WORK/"tokenizer_config.json", json.loads((source/"tokenizer_config.json").read_text()))
    (WORK/"chat_template.jinja").write_bytes((source/"chat_template.jinja").read_bytes())
    vocab_size = len(tokenizer)
    prepared, audit = [], []
    for row in rows:
        history = normalize(row["prompt"])
        target = normalize(row["completion"])
        prefix = tokenizer.apply_chat_template(history, tools=row["tools"],
                    add_generation_prompt=True, tokenize=False, enable_thinking=False)
        full = tokenizer.apply_chat_template(history+target, tools=row["tools"],
                    add_generation_prompt=False, tokenize=False, enable_thinking=False)
        # The actual 31B generation prefix forces an empty, closed thought channel
        # when thinking is disabled; historical assistant turns omit this bridge.
        # Keep the exact generation prefix in the input and supervise only the action.
        empty_thought = "<|channel>thought\n<channel|>"
        history_prefix = prefix[:-len(empty_thought)] if prefix.endswith(empty_thought) else prefix
        if not full.startswith(history_prefix):
            common = len(os.path.commonprefix([history_prefix, full]))
            save(WORK/"render-mismatch.json", dict(step=row["step"],common=common,
                prefix_length=len(prefix),full_length=len(full),
                prefix_context=prefix[max(0,common-100):common+250],
                full_context=full[max(0,common-100):common+250],
                prefix_suffix=prefix[-250:],full_suffix=full[-250:]))
            raise RuntimeError("Actual 31B chat template is not prefix-compatible")
        completion = full[len(history_prefix):]
        pids = tokenizer.encode(prefix, add_special_tokens=False)
        cids = tokenizer.encode(completion, add_special_tokens=False)
        if not pids or not cids or any(not 0 <= t < vocab_size for t in pids+cids):
            raise RuntimeError("Invalid rendered token ids")
        if len(pids)+len(cids) > config["max_length"]:
            raise RuntimeError("Sequence exceeds context; refusing silent truncation")
        if "<|tool_call>" not in completion:
            raise RuntimeError("Template dropped the assistant tool call")
        prepared.append(dict(instance_id=row["instance_id"], sample_id=row["instance_id"]+":"+str(row["step"]), step=row["step"], input_ids=pids+cids, prompt_length=len(pids)))
        audit.append(dict(instance_id=row["instance_id"], step=row["step"], prompt_tokens=len(pids), target_tokens=len(cids),
                          prompt_suffix=prefix[-180:], completion_prefix=completion[:180]))
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK/"prepared.jsonl").open("w", encoding="utf-8") as stream:
        for row in prepared:
            stream.write(json.dumps(row)+"\n")
    report = dict(status="DATA_READY", instance_ids=config["instance_ids"], steps=len(prepared),
                  model_source=config["model_source"], model_type=architecture.model_type,
                  dataset_sha256=sha(raw_path), config_sha256=sha(source/"config.json"),
                  tokenizer_sha256=sha(source/"tokenizer.json"),
                  template_sha256=sha(source/"chat_template.jinja"),
                  max_tokens=max(len(r["input_ids"]) for r in prepared),
                  total_target_tokens=sum(len(r["input_ids"])-r["prompt_length"] for r in prepared),
                  loss_scope="completion_only", truncated_steps=0, audit=audit)
    save(WORK/"data-report.json", report)
    log("DATA_READY", **{k:v for k,v in report.items() if k!="audit"})
    return source, prepared, report


def validate_device_map(devices):
    """Reject offloading and ancestor mappings that would recursively undo sharding."""
    if not devices or "" in devices or set(devices.values()) != set(range(4)):
        raise RuntimeError("Expected non-root, GPU-only placement across all four L4s")
    for name in devices:
        parts = name.split(".")
        if any(".".join(parts[:i]) in devices for i in range(1, len(parts))):
            raise RuntimeError("Device map contains overlapping ancestor and child entries")


def move_nested(value, device, torch):
    if torch.is_tensor(value):
        return value.to(device) if value.device != device else value
    if isinstance(value, dict):
        return {key: move_nested(item, device, torch) for key,item in value.items()}
    if isinstance(value, tuple):
        return tuple(move_nested(item, device, torch) for item in value)
    if isinstance(value, list):
        return [move_nested(item, device, torch) for item in value]
    return value


def transfer_hooks(model, prefix, torch):
    language = model.get_submodule(prefix)
    modules = list(language.layers) + [language.norm, model.get_output_embeddings()]
    for module in modules:
        device = next(module.parameters()).device
        original = module.forward
        def forwarded(*args, _forward=original, _device=device, **kwargs):
            return _forward(*move_nested(args, _device, torch),
                            **move_nested(kwargs, _device, torch))
        module.forward = forwarded


def batch(row, torch, device):
    inputs = torch.tensor([row["input_ids"]], dtype=torch.long, device=device)
    labels = inputs.clone()
    labels[:, :row["prompt_length"]] = -100
    return dict(input_ids=inputs, labels=labels, attention_mask=torch.ones_like(inputs))


def loss_for(model, row, torch, device):
    value = batch(row, torch, device)
    shifted = value["labels"][:, 1:]
    # The final norm and the input embedding can be on different GPUs.
    # CPU indices can select hidden states on any shard without a device mismatch.
    positions = (shifted[0] != -100).nonzero(as_tuple=True)[0].cpu()
    # PEFT keeps adapter master weights in FP32. Autocast prevents the wide
    # LoRA outputs from also becoming FP32, while retaining FP32 optimizer state.
    # The checkpointed backward restores this forward autocast context itself.
    with torch.autocast(device_type=value["input_ids"].device.type, dtype=torch.bfloat16):
        return model(**value, logits_to_keep=positions, shift_labels=shifted[:, positions]).loss


def loss_and_backward(model, row, torch, device):
    from peft.helpers import disable_input_dtype_casting
    # AMP handles the FP32 adapter weights. Avoid PEFT first making a wide
    # FP32 copy of its BF16 input, including during checkpoint recomputation.
    # Keep this context active until backward finishes, not just the forward.
    with disable_input_dtype_casting(model):
        loss = loss_for(model, row, torch, device)
        if not torch.isfinite(loss):
            raise RuntimeError("Nonfinite training loss")
        loss.backward()
    return loss


def memory_smoke_cases(rows):
    longest = max(rows, key=lambda row: len(row["input_ids"]))
    widest = max(rows, key=lambda row: len(row["input_ids"])-row["prompt_length"])
    cases = [("LONGEST_SAMPLE_BACKWARD_OK", longest)]
    if widest is not longest:
        cases.append(("MOST_TARGETS_BACKWARD_OK", widest))
    return cases


def train(config, source, rows, data_report):
    import checkpoint as ckpt
    import torch
    from accelerate.hooks import remove_hook_from_module
    from peft import LoraConfig, PeftModel, get_peft_model
    from safetensors import safe_open
    from transformers import AutoConfig, AutoModelForCausalLM, AutoModelForImageTextToText
    if not INPUT.is_dir() or torch.cuda.device_count() != 4:
        raise RuntimeError("GPU training is permitted only on Kaggle with four L4s")
    hardware = [dict(name=torch.cuda.get_device_name(i),
                    memory_gib=torch.cuda.get_device_properties(i).total_memory/2**30)
                for i in range(4)]
    if any("L4" not in item["name"] for item in hardware):
        raise RuntimeError("Expected exactly four NVIDIA L4 GPUs")
    torch.manual_seed(config["seed"])
    torch.cuda.manual_seed_all(config["seed"])
    architecture = AutoConfig.from_pretrained(source, local_files_only=True)
    text = getattr(architecture, "text_config", architecture)
    layers = int(text.num_hidden_layers)
    prefix = "model.language_model" if architecture.model_type == "gemma4" else "model"
    log("LOADING_31B", hardware=hardware, layers=layers, source=str(source),
        placement=MODEL_PLACEMENT, cuda_launch_blocking=os.environ.get("CUDA_LAUNCH_BLOCKING"),
        allocator_conf=os.environ.get("PYTORCH_ALLOC_CONF"))
    cls = AutoModelForImageTextToText if architecture.model_type=="gemma4" else AutoModelForCausalLM
    model = cls.from_pretrained(source, dtype=torch.bfloat16, attn_implementation="sdpa",
              local_files_only=True, low_cpu_mem_usage=True, **copy.deepcopy(MODEL_PLACEMENT))
    validate_device_map(model.hf_device_map)
    save(WORK/"device-map.json", model.hf_device_map)
    remove_hook_from_module(model, recurse=True)
    transfer_hooks(model, prefix, torch)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    targets = [name for name,module in model.named_modules()
               if name.startswith(prefix+".layers.") and isinstance(module, torch.nn.Linear)
               and name.rsplit(".",1)[-1] in config["projections"]]
    if not targets or any(not any(n.startswith(f"{prefix}.layers.{i}.") for n in targets)
                          for i in range(layers)):
        raise RuntimeError("LoRA targets do not cover every language layer")
    adapter = LoraConfig(r=config["lora_rank"], lora_alpha=config["lora_alpha"],
              lora_dropout=config["lora_dropout"], target_modules=targets,
              bias="none", task_type="CAUSAL_LM")
    model = get_peft_model(model, adapter)
    parameters = [p for p in model.parameters() if p.requires_grad]
    if any(p.requires_grad and "lora_" not in name for name,p in model.named_parameters()):
        raise RuntimeError("Base weights must remain frozen")
    optimizer = torch.optim.AdamW(parameters, lr=config["learning_rate"], weight_decay=0.)
    expected=ckpt.fingerprint(config,data_report)
    resume_path=ckpt.find_checkpoint([WORK/'checkpoints',INPUT],expected,
                                     config['resume_required'],log)
    resume_state=None
    progress=ckpt.initial_progress()
    if resume_path is not None:
        resume_state=ckpt.load_checkpoint(resume_path,model,optimizer,expected,rows,config,torch)
        progress=resume_state['progress']
        log('CHECKPOINT_LOADED',path=str(resume_path),updates=progress['updates'],
            epoch=progress['epoch'],position=progress['position'])
    metrics = dict(status="TRAINING", epochs_requested=5, epochs_completed=progress['epoch'], updates=progress['updates'],
                   expected_updates=5*len(rows), examples_per_epoch=len(rows),
                   hardware=hardware, model_source=config["model_source"], layers=layers,
                   trainable_parameters=sum(p.numel() for p in parameters),
                   targets=len(targets), data_report=data_report, config=config,
                   training_fingerprint=expected,resumed_from=str(resume_path) if resume_path else None)
    save(WORK/"results.json", metrics)
    log("MODEL_READY", trainable_parameters=metrics["trainable_parameters"],
        target_modules=len(targets), forward_autocast="bfloat16",
        backward_input_cast="disabled_through_checkpoint_recompute",
        trainable_dtypes=sorted({str(p.dtype) for p in parameters}),
        gpu_allocated_gib=[torch.cuda.memory_allocated(i)/2**30 for i in range(4)])
    input_device=model.get_input_embeddings().weight.device
    # Sequence length and the number of supervised logits stress different shards.
    smoke_report = []
    for event, row in memory_smoke_cases(rows):
        for i in range(4):
            torch.cuda.reset_peak_memory_stats(i)
        model.train()
        smoke = loss_and_backward(model, row, torch, input_device)
        if not any(p.grad is not None and p.grad.abs().sum().item()>0 for p in parameters):
            raise RuntimeError("Memory smoke produced no nonzero LoRA gradient")
        smoke_loss = float(smoke.detach().float().cpu())
        del smoke
        optimizer.zero_grad(set_to_none=True)
        entry = dict(event=event, instance_id=row['instance_id'], step=row["step"], tokens=len(row["input_ids"]),
            target_tokens=len(row["input_ids"])-row["prompt_length"], loss=smoke_loss,
            optimizer_updates=0,
            peak_allocated_gib=[torch.cuda.max_memory_allocated(i)/2**30 for i in range(4)])
        smoke_report.append(entry)
        save(WORK/"memory-smoke.json", smoke_report)
        log(**entry)
    if resume_state is not None:
        # Loading/smoke tests may consume RNG: restore only at the training boundary.
        ckpt.restore_rng(resume_state,torch)
        del resume_state
    ckpt.validate_progress(progress,rows,config)
    checkpoint_path=ckpt.save_checkpoint(WORK/'checkpoints',model,optimizer,progress,expected,torch)
    log('CHECKPOINT_SAVED',path=str(checkpoint_path),updates=progress['updates'])
    with (WORK/"loss.jsonl").open("w",encoding="utf-8") as history:
        for entry in progress['history']:
            history.write(json.dumps(entry)+'\n')
        history.flush()
        model.train()
        while progress['epoch']<config['epochs']:
            if STOP_REQUESTED or time.monotonic()-START>=config['run_time_seconds']:
                checkpoint_path=ckpt.save_checkpoint(WORK/'checkpoints',model,optimizer,progress,expected,torch)
                metrics.update(status='PAUSED',updates=progress['updates'],epochs_completed=progress['epoch'],
                               next_position=progress['position'],checkpoint=str(checkpoint_path),
                               elapsed_seconds=round(time.monotonic()-START,2),
                               pause_reason='signal' if STOP_REQUESTED else 'runtime_budget')
                save(WORK/'results.json',metrics)
                log('TRAINING_PAUSED',**{k:metrics[k] for k in ['updates','epochs_completed','next_position','checkpoint','pause_reason']})
                return
            epoch=progress['epoch']
            index=ckpt.epoch_order(len(rows),config['seed'],epoch)[progress['position']]
            row=rows[index]
            optimizer.zero_grad(set_to_none=True)
            loss=loss_and_backward(model,row,torch,input_device)
            if not any(p.grad is not None and p.grad.abs().sum().item()>0 for p in parameters):
                raise RuntimeError("No nonzero LoRA gradient")
            norm=torch.nn.utils.clip_grad_norm_(parameters,1.0)
            if not torch.isfinite(norm):raise RuntimeError("Nonfinite gradient norm")
            optimizer.step()
            value=float(loss.detach().float().cpu());del loss
            optimizer.zero_grad(set_to_none=True)
            entry=ckpt.advance(progress,row,value,config,len(rows))
            entry['elapsed_seconds']=round(time.monotonic()-START,2)
            history.write(json.dumps(entry)+'\n');history.flush()
            log('TRAIN_UPDATE',**entry)
            epoch_finished=progress['epoch']!=epoch
            if progress['updates']%config['checkpoint_every_updates']==0 or epoch_finished:
                ckpt.validate_progress(progress,rows,config)
                checkpoint_path=ckpt.save_checkpoint(WORK/'checkpoints',model,optimizer,progress,expected,torch)
                metrics.update(updates=progress['updates'],epochs_completed=progress['epoch'],
                               next_position=progress['position'],epoch_losses=progress['epoch_losses'],
                               checkpoint=str(checkpoint_path),elapsed_seconds=round(time.monotonic()-START,2))
                save(WORK/'results.json',metrics)
                log('CHECKPOINT_SAVED',updates=progress['updates'],path=str(checkpoint_path))
            if epoch_finished:
                metrics['last_epoch_loss']=progress['epoch_losses'][-1]
                log('EPOCH_SAVED',epoch=progress['epoch'],updates=progress['updates'],loss=metrics['last_epoch_loss'])
    model.save_pretrained(WORK/'adapter',safe_serialization=True)
    model.eval()
    probe=torch.tensor([rows[0]["input_ids"][:64]],dtype=torch.long,device=input_device)
    with torch.no_grad():
        with model.disable_adapter():
            base=model(input_ids=probe,logits_to_keep=1).logits.float()
        adapted=model(input_ids=probe,logits_to_keep=1).logits.float()
    delta=float((adapted-base).abs().max().cpu())
    if not delta>0:
        raise RuntimeError("Trained adapter has no measured effect")
    saved=WORK/"adapter/adapter_model.safetensors"
    with safe_open(saved,framework="pt",device="cpu") as tensors:
        if not list(tensors.keys()) or any(not torch.isfinite(tensors.get_tensor(k)).all() for k in tensors.keys()):
            raise RuntimeError("Invalid saved adapter")
    model=model.unload()
    model=PeftModel.from_pretrained(model,WORK/"adapter",is_trainable=False)
    with torch.no_grad():
        reloaded=model(input_ids=probe,logits_to_keep=1).logits.float()
    reload_error=float((reloaded-adapted).abs().max().cpu())
    if not torch.allclose(reloaded,adapted,atol=1e-3,rtol=1e-3):
        raise RuntimeError("Reloaded adapter logits do not match")
    if metrics["updates"]!=metrics["expected_updates"] or metrics["epochs_completed"]!=5:
        raise RuntimeError("The requested five full epochs were not completed")
    metrics.update(status="COMPLETE",adapter_sha256=sha(saved),adapter_bytes=saved.stat().st_size,
                   logit_max_abs_delta=delta,reload_max_abs_error=reload_error,
                   elapsed_seconds=round(time.monotonic()-START,2),
                   peak_allocated_gib=[torch.cuda.max_memory_allocated(i)/2**30 for i in range(4)],
                   validation_scope="13-task training pipeline, not generalization or leaderboard")
    save(WORK/"results.json",metrics)
    log("TRAINING_COMPLETE",epochs=5,updates=metrics["updates"],adapter_bytes=metrics["adapter_bytes"],
        logit_max_abs_delta=delta,reload_max_abs_error=reload_error)


def main():
    def request_stop(signum,frame):
        global STOP_REQUESTED
        STOP_REQUESTED=True
        log('STOP_REQUESTED',signal=signum)
    signal.signal(signal.SIGTERM,request_stop)
    signal.signal(signal.SIGINT,request_stop)
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",default="/kaggle/working/config.json")
    parser.add_argument("--folds",default="0")
    parser.add_argument("--use_wandb",default="False")
    parser.add_argument("--create_oof",default="False")
    args=parser.parse_args()
    if args.folds!="0" or args.use_wandb.lower()!="false" or args.create_oof.lower()!="false":
        raise ValueError("This 13-task workflow has one training split, no W&B and no OOF")
    if not INPUT.is_dir():
        raise RuntimeError("Run only on Kaggle; local GPU execution is prohibited")
    config=json.loads(Path(args.config).read_text())
    if config["epochs"]!=5 or config["gradient_accumulation"]!=1:
        raise ValueError("This authorized pilot is exactly five epochs with one example per update")
    os.environ["TOKENIZERS_PARALLELISM"]="false"
    # v4 reported an asynchronous CUDA launch failure during the first backward.
    # Surface the failing operator rather than attributing it to a later API call.
    os.environ["CUDA_LAUNCH_BLOCKING"]="1"
    # v5 passed both backward checks but failed after shorter training samples:
    # 1.54 GiB reserved/unallocated could not serve one 306 MiB allocation.
    os.environ["PYTORCH_ALLOC_CONF"]="expandable_segments:True"
    WORK.mkdir(parents=True,exist_ok=True)
    dependencies()
    source,rows,report=prepare(config)
    if config["mode"]=="prepare":
        save(WORK/"results.json",dict(status="PREPARED",data_report=report))
        return
    train(config,source,rows,report)


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        if INPUT.is_dir():
            save(WORK/"error.json",dict(type=type(error).__name__,message=str(error)))
        raise
