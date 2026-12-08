from __future__ import annotations
import hashlib, json, random, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
WORK = Path("/kaggle/working/exp004")
ADAPTER_DIR = Path("/kaggle/working/adapter")
MODEL_SLUG = "gemma-4-e2b-it-qat-q4_0-unquantized"
G4KIT_COMMIT = "a6276b0878714ed3adcc6da6844341592ebd940b"
CHAT_TEMPLATE_SHA256 = "33204f1acb5bd0002713e16a593847f24ceeafe711ed88bda2a352dc996a3373"
MAX_RUNTIME_SECONDS = 80 * 60
MAX_TRAIN_WINDOWS = 1024
MAX_VALID_WINDOWS = 64
MAX_SEQUENCE_LENGTH = 2048
MAX_STEPS = 600
GRADIENT_ACCUMULATION = 2
RANK = 16
LORA_ALPHA = 32
LEARNING_RATE = 1e-4
SEED = 20261027
SYSTEM_PROMPT = """You are the root software-engineering agent. Solve the current repository task and submit the smallest reliable patch.
Work directly in /workspace. Inspect the task, locate the relevant implementation, make the smallest business-code change, run a focused check, clean scratch files, and call submit_patch last. Do not modify tests or test-runner configuration to hide a failure."""
TOOL_DECLARATIONS = [
    {"type":"function","function":{"name":"run_command","description":"Execute a shell command in the repository workspace.","parameters":{"type":"object","properties":{"command":{"type":"string"}},"required":["command"]}}},
    {"type":"function","function":{"name":"submit_patch","description":"Submit the current repository diff.","parameters":{"type":"object","properties":{}}}},
    {"type":"function","function":{"name":"get_status","description":"Return budget and patch status.","parameters":{"type":"object","properties":{}}}},
    {"type":"function","function":{"name":"read_file","description":"Read a repository file.","parameters":{"type":"object","properties":{"filepath":{"type":"string"}},"required":["filepath"]}}},
    {"type":"function","function":{"name":"edit_file","description":"Replace a unique text block in an existing repository file.","parameters":{"type":"object","properties":{"filepath":{"type":"string"},"old_string":{"type":"string"},"new_string":{"type":"string"}},"required":["filepath","old_string","new_string"]}}},
    {"type":"function","function":{"name":"write_file","description":"Create or overwrite a repository file.","parameters":{"type":"object","properties":{"filepath":{"type":"string"},"content":{"type":"string"}},"required":["filepath","content"]}}},
    {"type":"function","function":{"name":"get_code_neighbors","description":"Find callers and callees of a symbol.","parameters":{"type":"object","properties":{"node":{"type":"string"}},"required":["node"]}}},
    {"type":"function","function":{"name":"search_similar_code","description":"Find similar code nodes.","parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}}},
    {"type":"function","function":{"name":"get_code_subgraph","description":"Return the induced code subgraph.","parameters":{"type":"object","properties":{"nodes":{"type":"array","items":{"type":"string"}}},"required":["nodes"]}}}
]

def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)

def locate_input(name: str) -> Path:
    matches = list(Path("/kaggle/input").rglob(name))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one {name}; found {len(matches)}")
    return matches[0]

def install_dependencies() -> None:
    # This BF16 training run does not use torchao quantization. Kaggle's old
    # optional torchao package makes PEFT fail even on ordinary nn.Linear layers.
    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "torchao"], check=True)
    sources = [p for p in Path("/kaggle/input").rglob("exp004-wheelhouse") if p.is_dir()]
    if len(sources) != 1:
        raise RuntimeError(f"Expected one offline wheelhouse; found {len(sources)}")
    wheelhouse = sources[0]
    manifest = json.loads((wheelhouse / "manifest.json").read_text(encoding="utf-8"))
    expected_python = ".".join(map(str, sys.version_info[:2]))
    if not manifest["python"].startswith(expected_python + "."):
        raise RuntimeError(f"Wheelhouse Python mismatch: {manifest['python']} vs {expected_python}")
    if manifest["g4kit_commit"] != G4KIT_COMMIT:
        raise RuntimeError("Unexpected renderer source revision")
    for name, expected in manifest["wheels"].items():
        if hashlib.sha256((wheelhouse / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Offline wheel hash mismatch: {name}")
    wheels = sorted(str(p) for p in wheelhouse.glob("*.whl"))
    if not wheels:
        raise RuntimeError("Offline wheelhouse is empty")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-index",
                    "--no-deps", *wheels], check=True)
    log(f"Installed {len(wheels)} verified offline wheels for Python {expected_python}")

def write_user_template(path: Path) -> None:
    value = {
        "user_message": (
            "## Repository Task\nRepository: <<REPO>>\n\n"
            "Problem statement:\n<<PROBLEM_STATEMENT>>\n\n"
            "Hints:\n\n## Task Budget\n"
            "- Time allowance: 10.0 minutes\n- Tool calls allowance: 40 calls\n"
            "- Max loop iterations: 100 turns\n\n## Execution Environment Rules\n"
            "- Work in /workspace; the environment is offline.\n"
            "- Use the available tools to inspect, change, and test the repository.\n"
            "- Do not change tests or test-runner configuration to hide a failure.\n\n"
            "## Code Intelligence Tools\n"
            "Use code graph and similar-code tools when they help locate relevant implementation."
        ),
        "tree_section": "\n\n## Workspace Layout\nTEXT\n<<WORKSPACE_TREE>>\nENDTEXT\n",
        "placeholders": {"repo":"<<REPO>>","problem_statement":"<<PROBLEM_STATEMENT>>","workspace_tree":"<<WORKSPACE_TREE>>"},
    }
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def render_training_data(corpus: Path, model_dir: Path, output_dir: Path) -> None:
    template = model_dir / "chat_template.jinja"
    digest = hashlib.sha256(template.read_bytes()).hexdigest()
    if digest != CHAT_TEMPLATE_SHA256:
        raise RuntimeError(f"Unexpected E2B chat template fingerprint: {digest}")
    log(f"Using checkpoint chat template SHA256 {digest}")
    user_template = WORK / "user_template.json"
    system_path = WORK / "system.md"
    tool_path = WORK / "tools.json"
    write_user_template(user_template)
    system_path.write_text(SYSTEM_PROMPT, encoding="utf-8")
    tool_path.write_text(json.dumps(TOOL_DECLARATIONS), encoding="utf-8")
    output_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "g4kit-render-distill", str(corpus), str(output_dir),
        "--system-prompt", str(system_path), "--user-template", str(user_template),
        "--tools", str(tool_path), "--template", str(template),
        "--tokenizer", str(model_dir), "--mode", "think", "--encoding", "single",
        "--max-len", str(MAX_SEQUENCE_LENGTH), "--valid-frac", "0.10",
        "--exclude-repos", "encode/httpx", "--mask-error-turns", "tool", "--limit", "128",
    ], check=True)

def sample_records(path: Path, limit: int, seed: int) -> list[dict]:
    records = []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                records.append(json.loads(line))
    random.Random(seed).shuffle(records)
    return records[:limit]

def make_rows(records: list[dict], tokenizer) -> list[dict]:
    rows = []
    for record in records:
        ids, labels = [], []
        for text, train in record["segments"]:
            part = tokenizer.encode(text, add_special_tokens=False)
            ids.extend(part)
            labels.extend(part if train else [-100] * len(part))
        if len(ids) <= MAX_SEQUENCE_LENGTH and any(x != -100 for x in labels):
            rows.append({"input_ids": ids, "labels": labels})
    if not rows:
        raise RuntimeError("No trainable windows were produced")
    return rows

def collate(rows, pad_id, torch):
    width = max(len(x["input_ids"]) for x in rows)
    inputs = torch.full((len(rows), width), pad_id, dtype=torch.long)
    labels = torch.full((len(rows), width), -100, dtype=torch.long)
    mask = torch.zeros((len(rows), width), dtype=torch.long)
    for i, row in enumerate(rows):
        n = len(row["input_ids"])
        inputs[i,:n] = torch.tensor(row["input_ids"], dtype=torch.long)
        labels[i,:n] = torch.tensor(row["labels"], dtype=torch.long)
        mask[i,:n] = 1
    return {"input_ids": inputs, "labels": labels, "attention_mask": mask}

def supervised_loss(model, batch):
    """Project only positions with a supervised next token, preserving masked CE."""
    if batch["labels"].shape[0] != 1:
        raise RuntimeError("This pilot expects one sequence per microbatch")
    next_labels = batch["labels"][:, 1:]
    positions = (next_labels[0] != -100).nonzero(as_tuple=True)[0]
    if positions.numel() == 0:
        raise RuntimeError("No supervised next-token labels")
    return model(**batch, logits_to_keep=positions,
                 shift_labels=next_labels[:, positions]).loss

def evaluate(model, rows, pad_id, torch) -> float:
    model.eval()
    values = []
    for row in rows[:32]:
        batch = {k:v.to("cuda") for k,v in collate([row], pad_id, torch).items()}
        with torch.no_grad():
            loss = supervised_loss(model, batch)
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite validation loss")
            values.append(float(loss.float().cpu()))
    return sum(values) / len(values)

def attach_lora(model):
    from peft import LoraConfig, get_peft_model
    import torch

    layer_count = int(model.config.text_config.num_hidden_layers)
    targets = {
        f"model.language_model.layers.{i}.self_attn.{projection}"
        for i in range(layer_count) for projection in ("q_proj", "o_proj")
    }
    modules = dict(model.named_modules())
    if any(not isinstance(modules.get(name), torch.nn.Linear) for name in targets):
        raise RuntimeError("Expected ordinary language-model q/o Linear layers")
    config = LoraConfig(
        r=RANK, lora_alpha=LORA_ALPHA, lora_dropout=0.05,
        target_modules=["q_proj", "o_proj"],
        exclude_modules=r".*(?:vision_tower|audio_tower).*",
        layers_to_transform=list(range(layer_count)), layers_pattern="layers",
        bias="none", task_type="CAUSAL_LM")
    model = get_peft_model(model, config)
    actual = {
        name.removeprefix("base_model.model.")
        for name, module in model.named_modules()
        if hasattr(module, "lora_A")
    }
    if actual != targets:
        raise RuntimeError(f"Wrong LoRA targets: missing={targets-actual}, extra={actual-targets}")
    return model

def main() -> None:
    if not Path("/kaggle/input").is_dir():
        raise RuntimeError("Run this script inside a Kaggle kernel")
    started = time.monotonic()
    deadline = started + MAX_RUNTIME_SECONDS
    WORK.mkdir(parents=True, exist_ok=True)
    install_dependencies()

    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoModelForImageTextToText, AutoTokenizer

    subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], check=True)
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported(including_emulation=False):
        raise RuntimeError("A CUDA GPU with native BF16 support is required")
    properties = torch.cuda.get_device_properties(0)
    log(f"GPU 0: {properties.name}; memory={properties.total_memory / 2**30:.2f} GiB")
    if properties.total_memory < 20 * 2**30:
        raise RuntimeError("Requested L4-class GPU was not allocated; stopping before data rendering")

    corpus = locate_input("conv_curated_v2.jsonl")
    model_dir = locate_input("config.json").parent
    if MODEL_SLUG not in str(model_dir).lower():
        raise RuntimeError(f"Wrong model source: {model_dir}")
    rendered = WORK / "rendered"
    render_training_data(corpus, model_dir, rendered)

    random.seed(SEED); torch.manual_seed(SEED); torch.cuda.manual_seed_all(SEED)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    train_rows = make_rows(sample_records(rendered / "train.jsonl", MAX_TRAIN_WINDOWS, SEED), tokenizer)
    valid_rows = make_rows(sample_records(rendered / "valid.jsonl", MAX_VALID_WINDOWS, SEED + 1), tokenizer)
    log(f"Trainable windows: train={len(train_rows)}, validation={len(valid_rows)}")
    pad_id = tokenizer.pad_token_id
    if pad_id is None:
        raise RuntimeError("Tokenizer has no pad token")

    log(f"Loading E2B checkpoint from {model_dir}")
    model = AutoModelForImageTextToText.from_pretrained(
        model_dir, torch_dtype=torch.bfloat16, attn_implementation="sdpa",
        low_cpu_mem_usage=True, local_files_only=True).to("cuda")
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()

    layer_count = int(model.config.text_config.num_hidden_layers)
    model = attach_lora(model)
    trainable = [p for p in model.parameters() if p.requires_grad]
    trainable_count = sum(p.numel() for p in trainable)
    if trainable_count == 0:
        raise RuntimeError("No LoRA parameters were selected")
    model.print_trainable_parameters()

    before_loss = evaluate(model, valid_rows, pad_id, torch)
    loader = DataLoader(train_rows, batch_size=1, shuffle=True,
        collate_fn=lambda rows:collate(rows,pad_id,torch), num_workers=0)
    iterator = iter(loader); optimizer = torch.optim.AdamW(trainable, lr=LEARNING_RATE, weight_decay=0.0)
    optimizer.zero_grad(set_to_none=True); completed = 0; started_train = time.monotonic(); recent = []

    while completed < MAX_STEPS and time.monotonic() < deadline:
        model.train(); loss_value = 0.0
        for _ in range(GRADIENT_ACCUMULATION):
            try: batch = next(iterator)
            except StopIteration:
                iterator = iter(loader); batch = next(iterator)
            batch = {k:v.to("cuda") for k,v in batch.items()}
            loss = supervised_loss(model, batch)
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite loss")
            (loss / GRADIENT_ACCUMULATION).backward()
            loss_value += float(loss.detach().float().cpu()) / GRADIENT_ACCUMULATION
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        completed += 1; optimizer.step(); optimizer.zero_grad(set_to_none=True); recent.append(loss_value)
        if completed % 25 == 0:
            log(f"step {completed}/{MAX_STEPS}; loss={sum(recent[-25:])/len(recent[-25:]):.4f}; elapsed={time.monotonic()-started_train:.0f}s")
    if completed < 100:
        raise RuntimeError(f"Training stopped too early: {completed} steps")
    after_loss = evaluate(model, valid_rows, pad_id, torch)

    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(ADAPTER_DIR, safe_serialization=True)

    probe = torch.tensor([tokenizer.encode("Please inspect this small Python bug.", add_special_tokens=False)], device="cuda")
    with torch.no_grad():
        with model.disable_adapter(): base = model(input_ids=probe).logits[:,-1,:].float()
        adapted = model(input_ids=probe).logits[:,-1,:].float()
    logit_delta = float((adapted-base).abs().max().cpu())
    if logit_delta <= 0:
        raise RuntimeError("Adapter canary did not change logits")

    subprocess.run(["g4kit-check-peft", str(ADAPTER_DIR), "--config-dir", str(model_dir),
                    "--expect-targets", "q_proj,o_proj", "--expect-layers", f"0-{layer_count-1}"], check=True)
    adapter_bytes = (ADAPTER_DIR / "adapter_model.safetensors").stat().st_size
    if adapter_bytes <= 0:
        raise RuntimeError("Adapter file is empty")
    metrics = {"base_model":MODEL_SLUG,
        "trainer":{"transformers":"5.13.1","peft":"0.21.2","g4kit_commit":G4KIT_COMMIT},
        "runtime":{"python":sys.version,"torch":torch.__version__,"cuda":torch.version.cuda,
        "gpu_name":properties.name,"gpu_memory_gib":properties.total_memory / 2**30,
        "peak_allocated_gib":torch.cuda.max_memory_allocated() / 2**30},
        "training":{"rank":RANK,"alpha":LORA_ALPHA,"target_modules":["q_proj","o_proj"],"layers":layer_count,
        "max_sequence_length":MAX_SEQUENCE_LENGTH,"train_windows":len(train_rows),"valid_windows":len(valid_rows),
        "steps":completed,"learning_rate":LEARNING_RATE,"initial_validation_loss":before_loss,
        "final_validation_loss":after_loss,"trainable_parameters":trainable_count,
        "adapter_logit_max_abs_delta":logit_delta,"adapter_bytes":adapter_bytes,
        "training_elapsed_seconds":round(time.monotonic()-started_train,1),
        "total_elapsed_seconds":round(time.monotonic()-started,1)}}
    Path("/kaggle/working/exp004-metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    log(f"Exported {ADAPTER_DIR} with {adapter_bytes} bytes")

if __name__ == "__main__":
    main()



