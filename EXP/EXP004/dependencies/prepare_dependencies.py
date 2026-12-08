"""CPU-only preparation for the competition's offline L4 training environment."""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import platform
import subprocess
import sys
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PACKAGES = ["transformers==5.13.1", "peft==0.21.2", "accelerate==1.11.0",
            "safetensors==0.8.0", "tokenizers==0.22.2"]
COMMIT = "a6276b0878714ed3adcc6da6844341592ebd940b"
KIT = "git+https://github.com/damsolanke/gemma4-swe-kit.git@" + COMMIT + "#egg=gemma4-swe-kit"


def main():
    wheels = Path("/kaggle/working/exp004-wheelhouse")
    wheels.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *PACKAGES], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", KIT], check=True)

    # Pin the dependency closure from this Linux image, excluding preinstalled
    # PyTorch and its CUDA runtime, which must not be replaced by this pilot.
    pending = [Requirement(spec).name for spec in PACKAGES] + ["gemma4-swe-kit"]
    versions = {}
    while pending:
        name = canonicalize_name(pending.pop())
        if name in versions or name == "torch":
            continue
        distribution = metadata.distribution(name)
        versions[name] = distribution.version
        for raw in distribution.requires or []:
            requirement = Requirement(raw)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                pending.append(requirement.name)
    specs = [f"{name}=={version}" for name, version in sorted(versions.items()) if name != "gemma4-swe-kit"]
    subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--no-deps",
                    "--only-binary=:all:", "--dest", str(wheels), *specs], check=True)
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps",
                    "--wheel-dir", str(wheels), KIT], check=True)
    manifest = {"python": platform.python_version(), "platform": platform.platform(),
                "g4kit_commit": COMMIT, "versions": versions,
                "wheels": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(wheels.glob("*.whl"))}}
    (wheels / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"OFFLINE_WHEELS_READY count={len(manifest['wheels'])} python={manifest['python']}", flush=True)


if __name__ == "__main__":
    main()
