import os,logging,subprocess,sys
from pathlib import Path
def set_environment():
    for name, value in {
        "TRANSFORMERS_NO_TF": "1", "TRANSFORMERS_NO_FLAX": "1", "TRANSFORMERS_OFFLINE": "1",
        "VLLM_NO_USAGE_STATS": "1", "VLLM_WORKER_MULTIPROC_METHOD": "spawn",
        "VLLM_ENGINE_READY_TIMEOUT_S": "1200", "VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS": "1",
        "NCCL_DEBUG": "WARN", "LITELLM_LOCAL_MODEL_COST_MAP": "True", "LITELLM_TELEMETRY": "False",
        "LITELLM_LOG": "WARNING", "OPENAI_API_KEY": "EMPTY", "LOCAL_API_KEY": "EMPTY",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "OTEL_SDK_DISABLED": "true",
        "OTEL_PYTHON_DISABLED": "true", "TOKENIZERS_PARALLELISM": "false",
    }.items():
        os.environ[name] = value
    for name in ("litellm", "LiteLLM", "httpx", "httpcore", "openai", "opentelemetry"):
        logging.getLogger(name).setLevel(logging.WARNING)

def install_wheels():
    wh = Path("/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse")
    if not wh.is_dir():
        matches = list(Path("/kaggle/input").rglob("swegemma-0.2.11-py3-none-any.whl"))
        if len(matches) != 1:
            raise RuntimeError("Official wheelhouse not mounted unambiguously")
        wh = matches[0].parent
    for pattern in ("/usr/local/lib/python*/dist-packages/*cutlass*.pth",
                    "/usr/local/lib/python*/site-packages/*cutlass*.pth"):
        import glob
        for name in glob.glob(pattern):
            Path(name).unlink(missing_ok=True)
    dst = Path("/tmp/exp012-wheelhouse"); dst.mkdir(exist_ok=True)
    wheels = []
    for wheel in sorted(wh.glob("*.whl")):
        if "cutlass" in wheel.name.lower():
            continue
        name = wheel.name.replace("cu128", "+cu128") if "cu128" in wheel.name and "+" not in wheel.name else wheel.name
        link = dst / name
        if not link.exists():
            link.symlink_to(wheel)
        wheels.append(str(link))
    if not wheels:
        raise RuntimeError("Empty official wheelhouse")
    log(f"Installing {len(wheels)} official offline wheels")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-index", "--no-deps", "--force-reinstall", *wheels],
                   check=True, timeout=1800)
    import importlib.metadata as md
    versions = {n: md.version(n) for n in ("swegemma", "adk-submission", "adk-eval-core", "google-adk", "vllm", "torch")}
    save_json(WORK / "runtime_versions.json", versions)
    log(f"Installed runtime: {versions}")

