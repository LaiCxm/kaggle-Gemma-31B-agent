"""Package the eight-task evaluation without embedding answers or weights."""
import ast
import base64
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE='google/gemma-4/Transformers/gemma-4-31b-it-qat-q4_0-unquantized/2'


def build():
    reference=ROOT/'EXP/EXP008/kernel/screen_public_tasks.py'
    text=reference.read_text(encoding='utf-8')
    parsed=ast.parse(text)
    setup='import os,logging,subprocess,sys\nfrom pathlib import Path\n'
    for node in parsed.body:
        if isinstance(node,ast.FunctionDef) and node.name in {'set_environment','install_wheels'}:
            setup+=ast.get_source_segment(text,node).replace('exp008','exp012')+'\n\n'
    with (ROOT/'EXP/EXP011/data/exp011-source.jsonl').open(encoding='utf-8') as stream:
        row=json.loads(stream.readline())
    policy={'system':row['prompt'][0]['content'],'tools':row['tools']}
    train=json.loads((ROOT/'EXP/EXP011/config/child-exp000.json').read_text())
    import importlib.util
    spec=importlib.util.spec_from_file_location('evaluate',HERE/'evaluate.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    tasks=module.selected_tasks(ROOT/'.kaggle_data/tasks.jsonl')
    if set(module.TASK_IDS)&set(train['instance_ids']):
        raise RuntimeError('Training/evaluation overlap')
    payload={'evaluate.py':(HERE/'evaluate.py').read_bytes(),'runtime_setup.py':setup.encode(),
             'policy.json':json.dumps(policy,ensure_ascii=False).encode()}
    (HERE/'policy.json').write_text(json.dumps(policy,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (HERE/'runtime_setup.py').write_text(setup,encoding='utf-8')
    script='import base64,gzip,pathlib,runpy,sys\np=pathlib.Path("/kaggle/working/exp012-code");p.mkdir(exist_ok=True)\n'
    for name,raw in payload.items():
        encoded=base64.b64encode(gzip.compress(raw,mtime=0)).decode()
        script+=f'(p/{name!r}).write_bytes(gzip.decompress(base64.b64decode({encoded!r})))\n'
    script+='sys.path.insert(0,str(p))\nsys.argv=[str(p/"evaluate.py")]\nrunpy.run_path(str(p/"evaluate.py"),run_name="__main__")\n'
    compile(script,'run_exp012.py','exec')
    target=HERE/'kernel';target.mkdir(exist_ok=True)
    (target/'run_exp012.py').write_text(script,encoding='utf-8')
    metadata=dict(id='laicxm/exp012-31b-lora-heldout-eight-evaluation',title='EXP012 31B LoRA Heldout Eight Evaluation',
        code_file='run_exp012.py',language='python',kernel_type='script',is_private=True,
        enable_gpu=True,enable_tpu=False,enable_internet=False,machine_shape='NvidiaL4',session_timeout_seconds=43200,
        docker_image='gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461',
        dataset_sources=['metric/gemma-4-developer-agent-wheelhouse'],model_sources=[BASE],
        competition_sources=['gemma-4-developer-agent'],kernel_sources=['laicxm/exp011-31b-easy13-lora-5ep/1'])
    (target/'kernel-metadata.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    manifest=dict(task_ids=module.TASK_IDS,training_overlap=[],adapter_sha256=module.ADAPTER_SHA,
        kernel_sha256=hashlib.sha256(script.encode()).hexdigest(),public_tasks=tasks,
        payload_sha256={key:hashlib.sha256(value).hexdigest() for key,value in payload.items()})
    (HERE/'outputs').mkdir(exist_ok=True)
    (HERE/'outputs/build_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'kernel':metadata['id'],'task_ids':module.TASK_IDS,'script_bytes':len(script),'training_overlap':[]}))
    return manifest


if __name__=='__main__':
    build()
