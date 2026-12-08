"""EXP006: CPU preparation or full-language E4B LoRA training. No grading submission.

Rendering boundary logic is adapted from Dmitrii Gluzdov's Apache-2.0
lora_build_external_A.py in the Gemma 4 Serving and LoRA Verification Kit.
Data: Nebius SWE-rebench OpenHands Qwen trajectories, CC-BY-4.0;
repository excerpts retain their bundled repository licence/NOTICE terms.
"""
from __future__ import annotations

import array
import collections
import copy
import csv
import hashlib
import importlib.metadata
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

MODE = "train"
MODEL_SLUG = "gemma-4-e4b-it-qat-q4_0-unquantized"
TEACHER = "Qwen/Qwen3-Coder-480B-A35B-Instruct"
MAX_SEQUENCE_LENGTH = 16384
RANK, LORA_ALPHA, LORA_DROPOUT = 16, 8, 0.05
LEARNING_RATE, GRADIENT_ACCUMULATION = 2e-5, 4
SEED = 20261029
PROJECTIONS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working/exp006")
FORCED = "<|channel>thought\n"
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC"}


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024**2), b""):
            result.update(block)
    return result.hexdigest()


def unique(name, root=None):
    found = list((ROOT if root is None else Path(root)).rglob(name))
    if len(found) != 1:
        raise RuntimeError(f"Expected one {name}, found {len(found)}")
    return found[0]


def install_dependencies():
    wheels = unique("exp004-wheelhouse")
    manifest = json.loads((wheels / "manifest.json").read_text())
    if not manifest["python"].startswith(f"{sys.version_info.major}.{sys.version_info.minor}."):
        raise RuntimeError("Offline wheelhouse Python mismatch")
    for name, expected in manifest["wheels"].items():
        if sha(wheels / name) != expected:
            raise RuntimeError(f"Offline wheel hash mismatch: {name}")
    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "torchao"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-index", "--no-deps",
                    *[str(wheels / name) for name in sorted(manifest["wheels"])]], check=True)
    log(f"OFFLINE_DEPENDENCIES_VERIFIED wheels={len(manifest['wheels'])}")


def model_dir():
    found = [p.parent for p in ROOT.rglob("config.json") if MODEL_SLUG in str(p).lower()]
    if len(found) != 1:
        raise RuntimeError(f"Expected one E4B v2 training model, found {len(found)}")
    return found[0]


def repo_split(repo):
    bucket = int(hashlib.sha256(repo.casefold().removesuffix(".git").encode()).hexdigest()[:8], 16) % 100
    return "valid" if bucket < 15 else "heldout" if bucket < 30 else "train"


def has_redaction(value):
    if isinstance(value, dict):
        return any(has_redaction(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(has_redaction(v) for v in value)
    return bool(value)


def selection_reason(record, index_row, public_repos, public_ids, seen):
    tier = index_row["tier"]
    if tier not in {"external_A", "external_B"}:
        return "excluded_tier"
    if record.get("tier") not in (None, "external_A", "external_tierA", "external_B", "external_tierB"):
        return "record_tier_mismatch"
    if record.get("id") != index_row["id"]:
        raise RuntimeError("Index/record id mismatch")
    if record.get("generating_model") != TEACHER or index_row["generating_model"] != TEACHER:
        return "not_qwen"
    if record.get("source_resolved_label") is not True:
        return "source_not_resolved"
    repo = str(record.get("repo", "")).casefold().removesuffix(".git")
    issue = str(record.get("issue_id") or record.get("instance") or "").casefold()
    if not repo or not issue:
        return "missing_identity"
    if repo != index_row["repository"].casefold() or issue != index_row["issue"].casefold():
        raise RuntimeError("Index/record repository or issue mismatch")
    if repo in public_repos or repo == "encode/httpx":
        return "competition_repository"
    if issue in public_ids:
        return "competition_instance"
    if record.get("repository_license") not in PERMISSIVE:
        return "unsupported_license"
    if has_redaction(record.get("redactions", {})):
        return "privacy_redaction"
    if (repo, issue) in seen:
        return "duplicate_issue"
    return None


def validate_messages(record):
    from jsonschema import Draft7Validator
    tools = {t["function"]["name"]: Draft7Validator(t["function"]["parameters"]) for t in record["tools"]}
    allowed = {"run_command", "read_file", "write_file", "edit_file", "submit_patch", "get_status",
               "get_code_neighbors", "get_code_subgraph", "search_similar_code"}
    if set(tools) != allowed:
        raise RuntimeError("Unexpected tool declarations")
    pending, actions, assistants = {}, [], []
    for i, message in enumerate(record["messages"]):
        if message["role"] == "assistant":
            assistants.append(i)
            for call in message.get("tool_calls") or []:
                function = call["function"]
                name = function["name"]
                if name not in tools:
                    raise RuntimeError("Undeclared tool call")
                args = function["arguments"]
                args = json.loads(args) if isinstance(args, str) else args
                tools[name].validate(args)
                if call["id"] in pending:
                    raise RuntimeError("Duplicate call id")
                pending[call["id"]] = name
                actions.append(name)
        elif message["role"] == "tool":
            if message.get("tool_call_id") not in pending:
                raise RuntimeError("Unpaired tool observation")
            del pending[message["tool_call_id"]]
    if pending or not actions or actions[-1] != "submit_patch":
        raise RuntimeError("Incomplete tool trace or missing final submission")
    if len(assistants) != len(record["sft_examples"]):
        raise RuntimeError("Assistant/example alignment mismatch")
    return assistants


def normalize(messages, history=False):
    result = copy.deepcopy(messages)
    for message in result:
        for call in message.get("tool_calls") or []:
            args = call["function"]["arguments"]
            if isinstance(args, str):
                call["function"]["arguments"] = json.loads(args)
        if history:
            if message["role"] == "assistant":
                message.pop("reasoning_content", None)
            if isinstance(message.get("content"), str):
                message["content"] = [{"type": "text", "text": message["content"]}]
    return result


def render_turn(tokenizer, messages, position, tools):
    # Same thought/action boundary as Kit, rendered with the actual E4B template.
    history = normalize(messages[:position], history=True)
    prefix = tokenizer.apply_chat_template(history, tools=tools, add_generation_prompt=True,
                                          tokenize=False, enable_thinking=True)
    target = normalize([messages[position]])[0]
    thought = target.pop("reasoning_content", "") or ""
    target.pop("reasoning", None)
    full = tokenizer.apply_chat_template(history + [target], tools=tools,
                                        add_generation_prompt=False, tokenize=False, enable_thinking=True)
    base = prefix[:-len(FORCED)] if prefix.endswith(FORCED) else prefix
    if not full.startswith(base):
        raise RuntimeError("E4B template is not prefix-compatible")
    action = full[len(base):]
    if action.endswith("<turn|>\n"):
        action = action[:-1]
    completion = (thought + "<channel|>" if prefix.endswith(FORCED) else FORCED + thought + "<channel|>") + action
    prompt_ids = tokenizer.encode(prefix, add_special_tokens=False)
    completion_ids = tokenizer.encode(completion, add_special_tokens=False)
    if not prompt_ids or not completion_ids:
        raise RuntimeError("Empty prompt or target")
    return prompt_ids, completion_ids, prefix, completion


def validate_token_ids(ids, vocab_size):
    if any(type(token) is not int or not 0 <= token < vocab_size for token in ids):
        raise RuntimeError("Invalid token id")


def prepare():
    log("PREP_IMPORT_TOKENIZER")
    from transformers import AutoTokenizer
    log("PREP_LOCATE_INPUTS")
    kit = unique("lora_index.csv").parent
    checkpoint = model_dir()
    tasks = [json.loads(line) for line in unique("tasks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    public_repos = {row["repo"].casefold() for row in tasks}
    public_ids = {row["instance_id"].casefold() for row in tasks}
    if len(tasks) != 129 or len(public_repos) != 4:
        raise RuntimeError("Unexpected public exclusion set")
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    vocab_size = len(tokenizer)  # Tokenizers get_vocab_size is costly: cache once, never per token.
    log("PREP_TOKENIZER_LOADED")
    index = list(csv.DictReader((kit / "lora_index.csv").open(encoding="utf-8")))
    wanted = [row for row in index if row["tier"] in {"external_A", "external_B"}]
    by_file = collections.defaultdict(dict)
    for row in wanted:
        by_file[row["file"]][int(row["line"])] = row
    if len(wanted) != 743 or len(by_file) != 5:
        raise RuntimeError("Kit snapshot is not the audited 14 A + 729 B release")
    output = Path("/kaggle/working/exp006-prepared")
    output.mkdir(parents=True, exist_ok=True)
    seen, fingerprints = set(), set()
    skipped = collections.Counter()
    stats = {split: {"steps": 0, "tokens": 0, "target_tokens": 0, "records": 0} for split in ("train", "valid", "heldout")}
    report = {"status": "PREPARING", "model": MODEL_SLUG, "teacher": TEACHER,
              "tiers": ["external_A", "external_B"], "max_length": MAX_SEQUENCE_LENGTH,
              "seed": SEED, "files": {}, "split": stats, "exclusions": dict(skipped),
              "public_exclusion_count": len(tasks), "source_labels_regraded": False,
              "tokenizer_sha256": sha(checkpoint / "tokenizer.json"),
              "chat_template_sha256": sha(checkpoint / "chat_template.jinja"),
              "config_sha256": sha(checkpoint / "config.json")}
    offset, total_records, rendered_changed, overlength = 0, 0, 0, 0
    manifest = []
    with (output / "tokens.bin").open("wb") as token_file:
        for filename, expected_lines in sorted(by_file.items()):
            path = kit / filename
            log(f"PREP_HASH_FILE {filename}; bytes={path.stat().st_size}")
            report["files"][filename] = {"sha256": sha(path), "bytes": path.stat().st_size}
            log(f"PREP_READ_FILE {filename}")
            with path.open(encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, 1):
                    row = expected_lines.get(line_number)
                    if row is None:
                        raise RuntimeError("Unindexed trajectory in input file")
                    record = json.loads(line)
                    total_records += 1
                    log(f"PREP_RECORD {total_records}/743; id={record.get('id')}; steps={len(manifest)}")
                    reason = selection_reason(record, row, public_repos, public_ids, seen)
                    if reason:
                        skipped[reason] += 1
                        continue
                    assistants = validate_messages(record)
                    repo, issue = row["repository"].casefold(), row["issue"].casefold()
                    fingerprint = record.get("action_sequence_sha256") or record["content_sha256"]
                    if fingerprint in fingerprints:
                        skipped["duplicate_action_hash"] += 1
                        continue
                    fingerprints.add(fingerprint)
                    seen.add((repo, issue))
                    split = repo_split(repo)
                    admitted = 0
                    for turn, position in enumerate(assistants):
                        source = record["sft_examples"][turn]
                        # Source lengths are only a cheap reject; E4B is rendered and counted below.
                        if source["context_tokens"] > MAX_SEQUENCE_LENGTH + 1024:
                            overlength += 1
                            continue
                        pids, cids, prefix, completion = render_turn(tokenizer, record["messages"], position, record["tools"])
                        if prefix != source["prefix"] or completion != source["completion"] or cids != source["completion_token_ids"]:
                            rendered_changed += 1
                        length = len(pids) + len(cids)
                        if length > MAX_SEQUENCE_LENGTH:
                            overlength += 1
                            continue
                        ids = pids + cids
                        validate_token_ids(ids, vocab_size)
                        binary = array.array("I", ids)
                        if binary.itemsize != 4 or sys.byteorder != "little":
                            raise RuntimeError("Unsupported token storage platform")
                        binary.tofile(token_file)
                        manifest.append({"offset": offset, "length": length, "prompt_length": len(pids),
                                         "repo": repo, "issue": issue, "trajectory": record["id"],
                                         "turn": turn, "tier": row["tier"], "split": split})
                        offset += length
                        admitted += 1
                        stats[split]["steps"] += 1
                        stats[split]["tokens"] += length
                        stats[split]["target_tokens"] += len(cids)
                    if admitted:
                        stats[split]["records"] += 1
                    else:
                        skipped["no_16k_steps"] += 1
                    if total_records % 50 == 0:
                        log(f"PREP records={total_records}/743; steps={len(manifest)}; split={stats}")
            if line_number != len(expected_lines):
                raise RuntimeError("Input file/index line count mismatch")
    if total_records != 743 or any(stats[split]["steps"] == 0 for split in stats):
        raise RuntimeError(f"Incomplete preparation: records={total_records}; stats={stats}; skips={dict(skipped)}")
    for split in stats:
        repos = {row["repo"] for row in manifest if row["split"] == split}
        stats[split]["repositories"] = len(repos)
    repo_sets = [{row["repo"] for row in manifest if row["split"] == split} for split in stats]
    if any(repo_sets[i] & repo_sets[j] for i in range(3) for j in range(i)):
        raise RuntimeError("Repository split leakage")
    with (output / "rows.jsonl").open("w", encoding="utf-8") as stream:
        for row in manifest:
            stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    meta = output / "model-meta"
    meta.mkdir(exist_ok=True)
    for name in ("config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json"):
        if (checkpoint / name).is_file():
            shutil.copyfile(checkpoint / name, meta / name)
    # Preserve attribution and source notices beside the derived token corpus.
    notices = output / "attribution"
    notices.mkdir(exist_ok=True)
    for name in ("README.md", "LICENSE.txt", "lora_teacher_licence.txt", "lora_sources_external_A.json", "lora_sources_external_B.json"):
        if (kit / name).is_file():
            shutil.copyfile(kit / name, notices / name)
    report.update(status="READY", source_records=total_records, selected_issues=len(seen),
                  exclusions=dict(skipped), overlength_steps=overlength, e4b_render_changed_steps=rendered_changed,
                  token_file_sha256=sha(output / "tokens.bin"), rows_sha256=sha(output / "rows.jsonl"),
                  total_token_ids=offset, bytes=(output / "tokens.bin").stat().st_size)
    save_json(output / "report.json", report)
    log("EXP006_DATA_READY " + json.dumps(report, separators=(",", ":")))


def attach_lora(model):
    import torch
    from peft import LoraConfig, get_peft_model
    expected = {name for name, module in model.named_modules()
                if name.startswith("model.language_model.layers.")
                and name.rsplit(".", 1)[-1] in PROJECTIONS and isinstance(module, torch.nn.Linear)}
    layers = int(model.config.text_config.num_hidden_layers)
    if not expected or any(not any(name.startswith(f"model.language_model.layers.{i}.") for name in expected) for i in range(layers)):
        raise RuntimeError("Missing full-language layer targets")
    config = LoraConfig(r=RANK, lora_alpha=LORA_ALPHA, lora_dropout=LORA_DROPOUT,
                        target_modules="^(?:" + "|".join(name.replace(".", r"\.") for name in sorted(expected)) + ")$",
                        bias="none", task_type="CAUSAL_LM")
    model = get_peft_model(model, config)
    actual = {name.removeprefix("base_model.model.") for name, module in model.named_modules() if hasattr(module, "lora_A")}
    if actual != expected:
        raise RuntimeError(f"LoRA coverage mismatch missing={expected-actual} extra={actual-expected}")
    if any("lora_" not in name for name, p in model.named_parameters() if p.requires_grad):
        raise RuntimeError("A base parameter was unfrozen")
    return model, expected


def read_row(tokens, row, torch, device):
    import numpy as np
    ids = np.array(tokens[row["offset"]:row["offset"] + row["length"]], dtype=np.int64)
    inputs = torch.from_numpy(ids).unsqueeze(0).to(device)
    labels = inputs.clone()
    labels[:, :row["prompt_length"]] = -100
    return {"input_ids": inputs, "labels": labels, "attention_mask": torch.ones_like(inputs)}


def install_model_parallel_hooks(model, torch):
    """Move Gemma4's positional custom arguments across explicit layer devices.

    Accelerate's generic hook handles keyword inputs, but Gemma4 passes hidden
    states, per-layer embeddings and shared KV state as positional/nested values.
    Without these hooks a split model reaches a layer with cuda:0 activations and
    cuda:1 weights.
    """
    def move(value, device):
        if torch.is_tensor(value):
            return value.to(device) if value.device != device else value
        if isinstance(value, dict):
            return value.__class__((key, move(item, device)) for key, item in value.items())
        if isinstance(value, tuple):
            return tuple(move(item, device) for item in value)
        if isinstance(value, list):
            return [move(item, device) for item in value]
        return value

    hooks = []
    language = model.get_submodule("model.language_model")
    # Accelerate replaces each dispatched module's forward with a wrapper that
    # calls `_old_forward`, bypassing ordinary child pre-hooks. Wrap that saved
    # function so Gemma4's positional/nested arguments are moved explicitly.
    for layer in language.layers:
        device = layer.input_layernorm.weight.device
        original = layer.forward
        def wrapped(*args, _original=original, _device=device, **kwargs):
            args = move(args, _device)
            kwargs = move(kwargs, _device)
            return _original(*args, **kwargs)
        layer.forward = wrapped
    for name in ("norm",):
        module = getattr(language, name, None)
        if module is not None:
            device = next(module.parameters()).device
            original = module.forward
            def wrapped_norm(*args, _original=original, _device=device, **kwargs):
                return _original(*move(args, _device), **move(kwargs, _device))
            module.forward = wrapped_norm
    head = getattr(model, "lm_head", None)
    if head is not None:
        device = next(head.parameters()).device
        original = head.forward
        def wrapped_head(*args, _original=original, _device=device, **kwargs):
            return _original(*move(args, _device), **move(kwargs, _device))
        head.forward = wrapped_head
    return hooks


def supervised_loss(model, batch):
    next_labels = batch["labels"][:, 1:]
    positions = (next_labels[0] != -100).nonzero(as_tuple=True)[0]
    if not positions.numel():
        raise RuntimeError("No supervised next-token positions")
    return model(**batch, logits_to_keep=positions, shift_labels=next_labels[:, positions]).loss


def evaluate(model, rows, tokens, torch, device):
    model.eval()
    total, count = 0.0, 0
    with torch.no_grad():
        for row in rows:
            batch = read_row(tokens, row, torch, device)
            loss = supervised_loss(model, batch)
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite evaluation loss")
            n = row["length"] - row["prompt_length"]
            total += float(loss.float().cpu()) * n
            count += n
    if not count:
        raise RuntimeError("Empty evaluation")
    return total / count


def checkpoint(model, optimizer, cursor, metrics, torch):
    target = WORK / "checkpoint"
    target.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(target / "adapter", safe_serialization=True)
    torch.save({"optimizer": optimizer.state_dict(), "cursor": cursor, "rng": torch.get_rng_state(),
                "cuda_rng": torch.cuda.get_rng_state_all()}, target / "trainer.pt")
    save_json(target / "progress.json", {**metrics, "cursor": cursor})


def restore_checkpoint(model, optimizer, metrics, torch, root=None):
    from peft import set_peft_model_state_dict
    from peft.utils.save_and_load import load_peft_weights
    candidates = list((ROOT if root is None else Path(root)).rglob("trainer.pt"))
    if not candidates:
        return 0
    if len(candidates) != 1:
        raise RuntimeError("Ambiguous resume checkpoint")
    folder = candidates[0].parent
    previous = json.loads((folder / "progress.json").read_text())
    for key in ("base_model", "rank", "alpha", "dropout", "learning_rate", "context", "target_modules", "train_rows"):
        if previous[key] != metrics[key]:
            raise RuntimeError(f"Resume recipe mismatch: {key}")
    for key in ("token_file_sha256", "rows_sha256"):
        if previous["selection"][key] != metrics["selection"][key]:
            raise RuntimeError(f"Resume corpus mismatch: {key}")
    state = torch.load(candidates[0], map_location="cpu", weights_only=True)
    cursor = state["cursor"]
    if cursor != previous["cursor"] or not 0 <= cursor <= metrics["train_rows"]:
        raise RuntimeError("Invalid resume cursor")
    set_peft_model_state_dict(model, load_peft_weights(str(folder / "adapter"), device="cpu"))
    optimizer.load_state_dict(state["optimizer"])
    torch.set_rng_state(state["rng"])
    torch.cuda.set_rng_state_all(state["cuda_rng"])
    metrics.update({key: previous[key] for key in ("updates", "initial_validation_loss")})
    metrics["resume_cursor"] = cursor
    metrics["previous_elapsed_seconds"] = previous.get("elapsed_seconds", 0)
    log(f"RESUME_CHECKPOINT cursor={cursor}; updates={metrics['updates']}")
    return cursor


def train():
    import numpy as np
    import torch
    from transformers import AutoConfig, AutoModelForImageTextToText, AutoTokenizer
    start = time.monotonic()
    WORK.mkdir(parents=True, exist_ok=True)
    ready = unique("exp006-prepared")
    report = json.loads((ready / "report.json").read_text())
    if report["status"] != "READY" or report["max_length"] != MAX_SEQUENCE_LENGTH or report["model"] != MODEL_SLUG:
        raise RuntimeError("Prepared data contract mismatch")
    if sha(ready / "tokens.bin") != report["token_file_sha256"] or sha(ready / "rows.jsonl") != report["rows_sha256"]:
        raise RuntimeError("Prepared data integrity failure")
    source = model_dir()
    for name, key in (("config.json", "config_sha256"), ("tokenizer.json", "tokenizer_sha256"), ("chat_template.jinja", "chat_template_sha256")):
        if sha(source / name) != report[key]:
            raise RuntimeError(f"Training/preparation model mismatch: {name}")
    rows = [json.loads(line) for line in (ready / "rows.jsonl").read_text().splitlines()]
    train_rows = [row for row in rows if row["split"] == "train"]
    valid = [row for row in rows if row["split"] == "valid"]
    # Fixed hash selection rather than the lexicographic first repositories/turns.
    valid = sorted(valid, key=lambda r: hashlib.sha256(f"{SEED}:{r['trajectory']}:{r['turn']}".encode()).hexdigest())[:64]
    random.Random(SEED).shuffle(train_rows)
    tokens = np.memmap(ready / "tokens.bin", mode="r", dtype="<u4")
    random.seed(SEED)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    count = torch.cuda.device_count()
    if count < 4 or not torch.cuda.is_bf16_supported(including_emulation=False):
        raise RuntimeError("This 16k BF16 experiment requires the competition 4-GPU allocation")
    hardware = [{"name": torch.cuda.get_device_properties(i).name,
                 "memory_gib": torch.cuda.get_device_properties(i).total_memory / 2**30} for i in range(count)]
    if any(gpu["memory_gib"] < 20 for gpu in hardware):
        raise RuntimeError("Expected four L4-class >=20GiB GPUs")
    config = AutoConfig.from_pretrained(source, local_files_only=True)
    layers = config.text_config.num_hidden_layers
    # Four-device explicit layer sharding; custom forwarding below handles PLE.
    devices = {"": 0}
    for i in range(layers):
        devices[f"model.language_model.layers.{i}"] = min(3, i * 4 // layers)
    log(f"LOADING_E4B hardware={hardware}; layers={layers}; train_steps={len(train_rows)}; valid_steps={len(valid)}")
    model = AutoModelForImageTextToText.from_pretrained(source, torch_dtype=torch.bfloat16,
                attn_implementation="sdpa", low_cpu_mem_usage=True, local_files_only=True, device_map=devices)
    from accelerate.hooks import remove_hook_from_module
    remove_hook_from_module(model, recurse=True)
    transfer_hooks = install_model_parallel_hooks(model, torch)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model, expected = attach_lora(model)
    parameters = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=LEARNING_RATE, weight_decay=0.0)
    metrics = {"status": "RUNNING", "base_model": MODEL_SLUG, "rank": RANK, "alpha": LORA_ALPHA,
               "dropout": LORA_DROPOUT, "learning_rate": LEARNING_RATE, "context": MAX_SEQUENCE_LENGTH,
               "target_modules": sorted(expected), "trainable_parameters": sum(p.numel() for p in parameters),
               "hardware": hardware, "selection": report, "updates": 0, "train_rows": len(train_rows),
               "public_task_evaluation": "NOT_RUN", "source_success_labels_regraded": False}
    save_json(WORK / "metrics.json", metrics)
    # Longest real supervised sequence must pass forward/backward before the epoch.
    longest = max(train_rows, key=lambda row: row["length"])
    model.train()
    loss = supervised_loss(model, read_row(tokens, longest, torch, "cuda:0"))
    loss.backward()
    if not torch.isfinite(loss) or not any(p.grad is not None and p.grad.abs().sum() > 0 for p in parameters):
        raise RuntimeError("16k gradient preflight failed")
    optimizer.zero_grad(set_to_none=True)
    log(f"GPU_PREFLIGHT_PASS sequence={longest['length']}; loss={float(loss.detach()):.4f}")
    cursor = restore_checkpoint(model, optimizer, metrics, torch)
    if "initial_validation_loss" not in metrics:
        metrics["initial_validation_loss"] = evaluate(model, valid, tokens, torch, "cuda:0")
    while cursor < len(train_rows):
        if time.monotonic() - start > 10.5 * 3600:
            metrics["status"] = "PARTIAL_TIME_GUARD"
            metrics["elapsed_seconds"] = round(time.monotonic() - start, 1)
            checkpoint(model, optimizer, cursor, metrics, torch)
            save_json(WORK / "metrics.json", metrics)
            log("TIME_GUARD_SAVED_PARTIAL_CHECKPOINT")
            return
        group = train_rows[cursor:cursor + GRADIENT_ACCUMULATION]
        total_labels = sum(row["length"] - row["prompt_length"] for row in group)
        model.train()
        optimizer.zero_grad(set_to_none=True)
        average = 0.0
        for row in group:
            loss = supervised_loss(model, read_row(tokens, row, torch, "cuda:0"))
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite training loss")
            scale = (row["length"] - row["prompt_length"]) / total_labels
            (loss * scale).backward()
            average += float(loss.detach().float().cpu()) * scale
        # Global norm across model-parallel devices; clip_grad_norm_ handles per-device groups.
        norm = torch.nn.utils.clip_grad_norm_(parameters, 1.0)
        if not torch.isfinite(norm):
            raise RuntimeError("Nonfinite gradient norm")
        optimizer.step()
        cursor += len(group)
        metrics["updates"] += 1
        metrics["last_training_loss"] = average
        metrics["elapsed_seconds"] = round(time.monotonic() - start, 1)
        if metrics["updates"] % 10 == 0 or metrics["updates"] == 1:
            log(f"TRAIN update={metrics['updates']}; rows={cursor}/{len(train_rows)}; loss={average:.4f}; elapsed={metrics['elapsed_seconds']}")
            save_json(WORK / "metrics.json", {**metrics, "cursor": cursor})
        if metrics["updates"] % 100 == 0:
            checkpoint(model, optimizer, cursor, metrics, torch)
    metrics["final_validation_loss"] = evaluate(model, valid, tokens, torch, "cuda:0")
    model.eval()
    sample = read_row(tokens, valid[0], torch, "cuda:0")["input_ids"][:, :64]
    with torch.no_grad():
        with model.disable_adapter():
            base = model(input_ids=sample, logits_to_keep=1).logits.float()
        adapted = model(input_ids=sample, logits_to_keep=1).logits.float()
    metrics["logit_max_abs_delta"] = float((adapted - base).abs().max().cpu())
    if not metrics["logit_max_abs_delta"] > 0:
        raise RuntimeError("Adapter has zero measured effect")
    adapter = Path("/kaggle/working/adapter")
    model.save_pretrained(adapter, safe_serialization=True)
    from safetensors import safe_open
    with safe_open(adapter / "adapter_model.safetensors", framework="pt", device="cpu") as saved:
        if not saved.keys() or any(not torch.isfinite(saved.get_tensor(key)).all() for key in saved.keys()):
            raise RuntimeError("Invalid exported adapter tensors")
    metrics.update(status="COMPLETE_TRAINING_PASS", cursor=cursor,
                   elapsed_seconds=round(time.monotonic() - start, 1),
                   peak_allocated_gib=[torch.cuda.max_memory_allocated(i) / 2**30 for i in range(count)],
                   adapter_sha256=sha(adapter / "adapter_model.safetensors"),
                   adapter_bytes=(adapter / "adapter_model.safetensors").stat().st_size)
    checkpoint(model, optimizer, cursor, metrics, torch)
    save_json(WORK / "metrics.json", metrics)
    save_json("/kaggle/working/exp006-metrics.json", metrics)
    for hook in transfer_hooks:
        hook.remove()
    log("EXP006_TRAINING_COMPLETE " + json.dumps({key: metrics[key] for key in ("updates", "cursor", "initial_validation_loss", "final_validation_loss", "elapsed_seconds")}))


def main():
    if not ROOT.is_dir():
        raise RuntimeError("Run in the prepared Kaggle environment")
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    install_dependencies()
    if MODE == "prepare":
        prepare()
    else:
        train()


if __name__ == "__main__":
    main()
