"""Freeze the 13-task data and generate separate CPU preflight and 4xL4 training kernels."""
from pathlib import Path
import argparse
import base64
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DATA=ROOT/"EXP/EXP005/reconstructed/easy13-20261119-100809/train.jsonl"
MODEL="google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--resume-source',help='Previous completed/failed kernel output, preferably owner/slug/version')
    parser.add_argument('--run-name',help='New kernel suffix for a resumed run, for example r1')
    args=parser.parse_args()
    if bool(args.resume_source)!=bool(args.run_name):
        raise ValueError('A resume source and a new run name must be specified together')
    source=HERE/"data/exp011-source.jsonl"
    source.parent.mkdir(parents=True,exist_ok=True)
    source.write_bytes(DATA.read_bytes())
    config=json.loads((HERE/"config/child-exp000.json").read_text())
    config["dataset_sha256"]=hashlib.sha256(source.read_bytes()).hexdigest()
    (HERE/"config/child-exp000.json").write_text(json.dumps(config,indent=2)+"\n")
    for mode,slug in [("prepare","exp011-31b-data-preflight"),("train","exp011-31b-easy13-lora-5ep")]:
        if args.resume_source and mode=='prepare':continue
        suffix='-'+args.run_name if args.run_name else ''
        slug+=suffix
        target=HERE/("preflight" if mode=="prepare" else "kernel"+suffix)
        target.mkdir(parents=True,exist_ok=True)
        settings={**config,"mode":mode,"resume_required":bool(args.resume_source)}
        payloads={"train.py":(HERE/"train.py").read_bytes(),
                  "checkpoint.py":(HERE/"checkpoint.py").read_bytes(),
                  "train.jsonl":source.read_bytes(),
                  "config.json":json.dumps(settings).encode()}
        script="import base64,gzip,pathlib,runpy,sys\n"
        for name,raw in payloads.items():
            encoded=base64.b64encode(gzip.compress(raw,mtime=0)).decode()
            script+=f"pathlib.Path('/kaggle/working/{name}').write_bytes(gzip.decompress(base64.b64decode({encoded!r})))\n"
        script+="sys.path.insert(0,'/kaggle/working')\n"
        script+="sys.argv=['train.py','--config','/kaggle/working/config.json','--folds','0','--use_wandb','False','--create_oof','False']\n"
        script+="runpy.run_path('/kaggle/working/train.py',run_name='__main__')\n"
        (target/"run_exp011.py").write_text(script,encoding="utf-8")
        metadata=dict(id="laicxm/"+slug,title="EXP011 31B "+("Data Preflight" if mode=="prepare" else "Easy13 LoRA 5ep")+(" "+args.run_name if args.run_name else ''),
            code_file="run_exp011.py",language="python",kernel_type="script",is_private=True,
            enable_gpu=mode=="train",enable_tpu=False,enable_internet=False,
            docker_image="gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
            session_timeout_seconds=43200 if mode=="train" else 7200,dataset_sources=[],
            model_sources=[MODEL],competition_sources=["gemma-4-developer-agent"],
            kernel_sources=["laicxm/exp004-e2b-lora-offline-dependencies"])
        if mode=="train":
            metadata["machine_shape"]="NvidiaL4"
        if args.resume_source:
            metadata['kernel_sources'].append(args.resume_source)
        (target/"kernel-metadata.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(dict(mode=mode,kernel=metadata["id"],script_bytes=len(script),dataset_sha256=config["dataset_sha256"])))


if __name__=="__main__":
    main()
