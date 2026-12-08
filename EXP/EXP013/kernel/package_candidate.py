"""CPU-only packaging: exact EXP003 V2 plus the final EXP011 adapter."""
import base64
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASELINE_ZIP_B64 = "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"
BASELINE_SHA256 = "5872220caee51d7c4de969f83453b9173221c247858f3e7f2516e6809350087c"
WEIGHTS_SHA256 = "1aba53bc035a37cf0d5c3ec3e39f84de6e4b3c46b9b3d53cb84eaa5dd9d7e562"
CONFIG_SHA256 = "1618ca5f78696827cb794aa4ea4d2e13afd70467fccd108b1371559fc2c1f8e0"
WEIGHTS_BYTES = 244980744
ADAPTER = "exp011_easy13"
MODEL = "gemma-4-31b-it-qat-w4a16-ct"
EXPECTED_NAMES = {"agent.yaml", "code_analyzer.yaml", "eval_config.yaml",
                  "configs/sampling.yaml", "configs/analyzer_sampling.yaml",
                  "prompts/system.md", "prompts/code_analyzer.md"}


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def baseline_files():
    data = base64.b64decode(BASELINE_ZIP_B64, validate=True)
    if hashlib.sha256(data).hexdigest() != BASELINE_SHA256:
        raise RuntimeError("Historical V2 archive hash mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if set(archive.namelist()) != EXPECTED_NAMES or len(archive.namelist()) != 7 or archive.testzip():
            raise RuntimeError("Historical V2 archive contents mismatch")
        return {name: archive.read(name) for name in archive.namelist()}


def with_adapter(files):
    result = dict(files)
    anchor = ("model: " + MODEL + "\n").encode()
    for name in ("agent.yaml", "code_analyzer.yaml"):
        if files[name].count(anchor) != 1 or b"adapter:" in files[name]:
            raise RuntimeError("Unexpected V2 model declaration")
        result[name] = files[name].replace(anchor, anchor + f"adapter: {ADAPTER}\n".encode(), 1)
    return result


def check_source(source):
    for name, expected in (("adapter_config.json", CONFIG_SHA256), ("adapter_model.safetensors", WEIGHTS_SHA256)):
        path = source / name
        if sha256(path) != expected:
            raise RuntimeError(f"Final EXP011 identity mismatch: {name}")
    if (source / "adapter_model.safetensors").stat().st_size != WEIGHTS_BYTES:
        raise RuntimeError("Wrong adapter byte count")
    config = json.loads((source / "adapter_config.json").read_text())
    if config["r"] != 8 or config["lora_alpha"] != 4 or config["peft_type"] != "LORA":
        raise RuntimeError("Wrong LoRA configuration")
    return config


def check_files(root, expected):
    for name, value in expected.items():
        if (root / name).read_bytes() != value:
            raise RuntimeError(f"Unexpected V2 change: {name}")
    names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    adapter_files = {f"adapters/{ADAPTER}/{n}" for n in ("adapter_config.json", "adapter_model.safetensors")}
    if names != set(expected) | adapter_files:
        raise RuntimeError("Submission contains missing or extra files")


def main():
    inputs = Path("/kaggle/input")
    sources = [p.parent for p in inputs.rglob("adapter_config.json")
               if p.parent.name == "adapter" and p.parent.parent.name == "exp011"]
    if len(sources) != 1:
        raise RuntimeError(f"Expected one final EXP011 adapter, found {len(sources)}")
    source = sources[0]
    config = check_source(source)
    results = json.loads((source.parent / "results.json").read_text())
    if (results["status"], results["epochs_completed"], results["updates"], results["adapter_sha256"]) != (
            "COMPLETE", 5, 470, WEIGHTS_SHA256):
        raise RuntimeError("Training completion evidence mismatch")
    originals = baseline_files()
    expected = with_adapter(originals)
    root = Path(tempfile.mkdtemp(prefix="exp013-submission-"))
    for name, value in expected.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
    destination = root / "adapters" / ADAPTER
    destination.mkdir(parents=True)
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copyfile(source / name, destination / name)
    check_files(root, expected)
    check_source(destination)

    prefixes = ("adk_submission-", "adk_eval_core-", "swegemma-", "google_adk-", "google_genai-", "safetensors-")
    wheels = []
    for prefix in prefixes:
        found = list(inputs.rglob(prefix + "*.whl"))
        if len(found) != 1:
            raise RuntimeError(f"Missing or ambiguous official wheel: {prefix}")
        wheels.append(str(found[0]))
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-index", "--no-deps", *wheels], check=True)
    import numpy as np
    from safetensors import safe_open
    with safe_open(destination / "adapter_model.safetensors", framework="np") as tensors:
        names = list(tensors.keys())
        if len(names) != 820 or not all("model.language_model.layers." in n and ".lora_" in n for n in names):
            raise RuntimeError("Unexpected adapter tensor coverage")
        if not all(np.isfinite(tensors.get_tensor(name)).all() for name in names):
            raise RuntimeError("Nonfinite LoRA weights")
    from adk_submission import validate_directory, discover_adapters, discover_declared_models
    from adk_submission.yaml_loader import load_yaml
    from adk_submission.schema import SandboxedAgentConfig
    from swegemma.config import build_submission_limits
    limits, generation = build_submission_limits()
    validate_directory(root, limits=limits)
    manifest = discover_adapters(root, adapter_extensions=limits.adapter_extensions)
    if set(manifest.adapters) != {ADAPTER} or manifest.adapters[ADAPTER].rank != 8:
        raise RuntimeError("Official adapter discovery mismatch")
    if set(discover_declared_models(root)) != {MODEL}:
        raise RuntimeError("Single-model rule mismatch")
    for name in ("agent.yaml", "code_analyzer.yaml"):
        raw = load_yaml(root / name, root_dir=root, limits=limits)
        SandboxedAgentConfig.model_validate(raw)
        generation.validate_config(raw["generate_content_config"], agent_name=raw["name"])
        if raw["adapter"] != ADAPTER or raw["model"] != MODEL:
            raise RuntimeError("Agent adapter routing mismatch")

    work = Path("/kaggle/working")
    archive_path = work / "submission.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())
    hashes = {p.relative_to(root).as_posix(): sha256(p) for p in sorted(root.rglob("*")) if p.is_file()}
    with zipfile.ZipFile(archive_path) as archive:
        if archive.testzip() or len(archive.namelist()) != 9 or set(archive.namelist()) != set(hashes):
            raise RuntimeError("Archive CRC or membership mismatch")
        for name, expected_hash in hashes.items():
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected_hash:
                    raise RuntimeError(f"Archive content hash mismatch: {name}")
        unpacked = sum(item.file_size for item in archive.infolist())
        if unpacked >= 3 * 1024**3:
            raise RuntimeError("Archive exceeds official unpacked limit")
    report = {"status": "PASS", "official_schema_and_adapter_discovery": "PASS",
              "baseline_archive_sha256": BASELINE_SHA256,
              "adapter_source": "laicxm/exp011-31b-easy13-lora-5ep/1:exp011/adapter",
              "adapter_sha256": WEIGHTS_SHA256, "adapter_rank": config["r"],
              "agents_using_adapter": ["native_31b_with_triage", "code_analyzer_agent"],
              "baseline_only_changes": ["agent.yaml:add adapter", "code_analyzer.yaml:add adapter", "add two adapter files"],
              "prompts_sampling_and_budgets_byte_identical": True,
              "finite_tensors": len(names), "archive_bytes": archive_path.stat().st_size,
              "unpacked_bytes": unpacked, "archive_sha256": sha256(archive_path), "file_sha256": hashes,
              "competition_backend_inference_tested": False, "gpu_used_for_packaging": False}
    (work / "package-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("PACKAGE_READY", json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
