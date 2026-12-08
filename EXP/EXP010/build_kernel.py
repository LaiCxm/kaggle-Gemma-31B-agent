"""Freeze the one-task data and generate separate CPU preflight and 4xL4 training kernels."""
from pathlib import Path
import base64
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DATA=ROOT/"EXP/EXP005/reconstructed/fastapi_14448/20261118-160344/train.jsonl"
MODEL="google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2"


def main():
    source=HERE/"data/exp010-source.jsonl"
    source.parent.mkdir(parents=True,exist_ok=True)
    source.write_bytes(DATA.read_bytes())
    config=json.loads((HERE/"config/child-exp000.json").read_text())
    config["dataset_sha256"]=hashlib.sha256(source.read_bytes()).hexdigest()
    (HERE/"config/child-exp000.json").write_text(json.dumps(config,indent=2)+"\n")
    for mode,slug in [("prepare","exp010-31b-data-preflight"),("train","exp010-31b-one-task-lora-5ep")]:
        target=HERE/("preflight" if mode=="prepare" else "kernel")
        target.mkdir(parents=True,exist_ok=True)
        settings={**config,"mode":mode}
        payloads={"train.py":(HERE/"train.py").read_bytes(),
                  "train.jsonl":source.read_bytes(),
                  "config.json":json.dumps(settings).encode()}
        script="import base64,gzip,pathlib,runpy,sys\n"
        for name,raw in payloads.items():
            encoded=base64.b64encode(gzip.compress(raw,mtime=0)).decode()
            script+=f"pathlib.Path('/kaggle/working/{name}').write_bytes(gzip.decompress(base64.b64decode({encoded!r})))\n"
        script+="sys.argv=['train.py','--config','/kaggle/working/config.json','--folds','0','--use_wandb','False','--create_oof','False']\n"
        script+="runpy.run_path('/kaggle/working/train.py',run_name='__main__')\n"
        (target/"run_exp010.py").write_text(script,encoding="utf-8")
        metadata=dict(id="laicxm/"+slug,title="EXP010 31B "+("Data Preflight" if mode=="prepare" else "One Task LoRA 5ep"),
            code_file="run_exp010.py",language="python",kernel_type="script",is_private=True,
            enable_gpu=mode=="train",enable_tpu=False,enable_internet=False,
            docker_image="gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
            session_timeout_seconds=43200 if mode=="train" else 7200,dataset_sources=[],
            model_sources=[MODEL],competition_sources=["gemma-4-developer-agent"],
            kernel_sources=["laicxm/exp004-e2b-lora-offline-dependencies"])
        if mode=="train":
            metadata["machine_shape"]="NvidiaL4"
        (target/"kernel-metadata.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(dict(mode=mode,kernel=metadata["id"],script_bytes=len(script),dataset_sha256=config["dataset_sha256"])))


if __name__=="__main__":
    main()
