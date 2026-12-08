"""Push exactly one private 4xL4 evaluation and verify the remote source."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

HERE=Path(__file__).resolve().parent
REF='laicxm/exp012-31b-lora-heldout-eight-evaluation'


def main():
    os.environ.update(HTTP_PROXY='http://127.0.0.1:7897',HTTPS_PROXY='http://127.0.0.1:7897',
                      NO_PROXY='api.kaggle.com,www.kaggle.com,kaggle.com,localhost,127.0.0.1')
    output=HERE/'outputs/launch-v1';output.mkdir(exist_ok=True)
    api=KaggleApi();api.authenticate()
    source=api.kernels_status('laicxm/exp011-31b-easy13-lora-5ep').to_dict()
    (output/'training-source-status.json').write_text(json.dumps(source,default=str,indent=2)+'\n')
    if 'complete' not in str(source.get('status','')).lower():
        raise RuntimeError('Training source is not COMPLETE')
    # Kaggle returns 403 (not 404) for a new private slug. Query our own list
    # rather than mistaking this response for an authentication failure.
    matches=api.kernels_list(mine=True,search='exp012',page_size=100) or []
    if any(REF.lower() in json.dumps(row.to_dict()).lower() for row in matches):
        raise RuntimeError('Evaluation slug already exists; inspect before pushing another version')
    response=api.kernels_push(str(HERE/'kernel'),timeout='43200',acc='NvidiaL4').to_dict()
    (output/'push.json').write_text(json.dumps(response,default=str,indent=2)+'\n')
    print(json.dumps(response,default=str),flush=True)
    actual=response['ref'].removeprefix('/code/')
    status=api.kernels_status(actual).to_dict()
    (output/'status.json').write_text(json.dumps(status,default=str,indent=2)+'\n')
    print(json.dumps(status,default=str),flush=True)
    remote=output/'remote-source';remote.mkdir(exist_ok=True)
    api.kernels_pull(actual,str(remote),metadata=True)
    scripts=[p for p in remote.iterdir() if p.suffix=='.py']
    if len(scripts)!=1:raise RuntimeError('Remote script is ambiguous')
    local=(HERE/'kernel/run_exp012.py').read_text(encoding='utf-8')
    downloaded=scripts[0].read_text(encoding='utf-8')
    check=dict(kernel=REF,source_equal=local==downloaded,
               local_lf_sha256=hashlib.sha256(local.encode()).hexdigest(),
               remote_lf_sha256=hashlib.sha256(downloaded.encode()).hexdigest(),
               checked_at=datetime.now().astimezone().isoformat())
    (output/'verification.json').write_text(json.dumps(check,indent=2)+'\n')
    print(json.dumps(check),flush=True)
    if not check['source_equal']:raise RuntimeError('Remote source differs')


if __name__=='__main__':main()
