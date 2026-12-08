"""Audit downloaded EXP011 JSON logs and plot training loss on CPU."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import random

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE=Path(__file__).resolve().parent
OUT=HERE/'outputs/training-v1-result'


def load(name):
    paths=list(OUT.rglob(name))
    if len(paths)!=1:raise RuntimeError(f'Expected one {name}, found {len(paths)}')
    return json.loads(paths[0].read_text(encoding='utf-8'))


def main():
    results=load('results.json');report=load('data-report.json');api=load('api-status.json')
    config=json.loads((HERE/'config/child-exp000.json').read_text(encoding='utf-8'))
    source=HERE/'data/exp011-source.jsonl'
    raw=source.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==config['dataset_sha256']==report['dataset_sha256']
    assert results['config']==config and api['status']=='COMPLETE' and results['status']=='COMPLETE'
    assert results['updates']==results['expected_updates']==470 and results['epochs_completed']==5
    assert len(results['hardware'])==4 and all('L4' in h['name'] for h in results['hardware'])
    assert report['steps']==94 and report['truncated_steps']==0
    assert results['resumed_from'] is None
    data=[json.loads(line) for line in raw.decode('utf-8').splitlines()]
    losses=[json.loads(s) for s in next(OUT.rglob('loss.jsonl')).read_text().splitlines()]
    assert len(losses)==470 and [r['update'] for r in losses]==list(range(1,471))
    assert all(math.isfinite(r['loss']) and r['loss']>=0 and r['target_tokens']>0 for r in losses)
    targets={(r['instance_id'],r['step']):r['target_tokens'] for r in report['audit']}
    expected_samples=[r['instance_id']+':'+str(r['step']) for r in data]
    epoch_stats=[];by_task=defaultdict(list)
    for epoch in range(1,6):
        group=[r for r in losses if r['epoch']==epoch]
        assert len(group)==94 and len({r['sample_id'] for r in group})==94
        indices=list(range(94));random.Random(config['seed']+epoch-1).shuffle(indices)
        assert [r['sample_id'] for r in group]==[expected_samples[i] for i in indices]
        assert Counter(r['instance_id'] for r in group)==Counter(config['sample_counts'])
        assert all(r['target_tokens']==targets[(r['instance_id'],r['step'])] for r in group)
        count=sum(r['target_tokens'] for r in group)
        mean=sum(r['loss']*r['target_tokens'] for r in group)/count
        assert math.isclose(mean,results['epoch_losses'][epoch-1],rel_tol=1e-12)
        epoch_stats.append(dict(epoch=epoch,updates=94,target_tokens=count,token_weighted_loss=mean))
        for r in group:by_task[(r['instance_id'],epoch)].append(r)
    task_stats={}
    for iid in config['instance_ids']:
        task_stats[iid]=[sum(r['loss']*r['target_tokens'] for r in by_task[(iid,e)])/sum(r['target_tokens'] for r in by_task[(iid,e)]) for e in range(1,6)]
    persisted=json.loads(next(OUT.glob('*.log')).read_text(encoding='utf-8'))
    events=[]
    for entry in persisted:
        for line in entry.get('data','').splitlines():
            try:value=json.loads(line)
            except json.JSONDecodeError:continue
            if isinstance(value,dict) and 'event' in value:events.append(value)
    counts=Counter(e['event'] for e in events)
    assert counts['TRAIN_UPDATE']==470 and counts['EPOCH_SAVED']==5 and counts['TRAINING_COMPLETE']==1
    assert counts['TRAINING_PAUSED']==counts['CHECKPOINT_LOADED']==0
    assert [e['update'] for e in events if e['event']=='TRAIN_UPDATE']==list(range(1,471))
    checkpoints={p.parent.name:json.loads(p.read_text()) for p in OUT.rglob('checkpoint.json')}
    assert set(checkpoints)=={'checkpoint-000465','checkpoint-000470'}
    final=checkpoints['checkpoint-000470']
    assert final['epoch']==5 and final['position']==0 and final['updates']==470
    assert all(c['fingerprint']==results['training_fingerprint'] for c in checkpoints.values())
    assert final['files']['adapter/adapter_model.safetensors']==results['adapter_sha256']
    assert all('training-state.pt' in c['files'] for c in checkpoints.values())
    smoke=load('memory-smoke.json')
    assert len(smoke)==2 and all(math.isfinite(r['loss']) for r in smoke)
    assert results['reload_max_abs_error']==0 and results['logit_max_abs_delta']>0
    means=[e['token_weighted_loss'] for e in epoch_stats]
    inspection=dict(status='CLOUD_TRAINING_VERIFIED',epochs=5,updates=470,tasks=13,
        epoch_stats=epoch_stats,per_task_epoch_losses=task_stats,
        first_to_last_epoch_reduction_percent=100*(1-means[-1]/means[0]),
        epoch4_to_epoch5_reduction_percent=100*(1-means[-1]/means[-2]),
        all_tasks_decreased=all(v[-1]<v[0] for v in task_stats.values()),
        elapsed_seconds=results['elapsed_seconds'],peak_allocated_gib=results['peak_allocated_gib'],
        adapter_bytes=results['adapter_bytes'],adapter_sha256=results['adapter_sha256'],
        reload_max_abs_error=results['reload_max_abs_error'],checkpoint_steps=[465,470],
        event_counts=dict(counts),dataset_sha256=config['dataset_sha256'],
        model_weights_downloaded_locally=False,resume_needed=False,independent_validation=False,
        notes=['Elapsed time includes model loading, smoke checks and checkpoint writes.',
               'Training loss only; no held-out or leaderboard evaluation.',
               'Large adapter/optimizer artifacts remain in Kaggle; local copies are metadata and logs.'])
    (OUT/'inspection.json').write_text(json.dumps(inspection,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

    font_manager.fontManager.addfont('C:/Windows/Fonts/msyh.ttc')
    plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,
                         'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold'})
    xs=[r['update'] for r in losses];ys=[r['loss'] for r in losses]
    smooth=[sum(ys[max(0,i-19):i+1])/len(ys[max(0,i-19):i+1]) for i in range(len(ys))]
    fig,(left,right)=plt.subplots(1,2,figsize=(13.8,5.7),gridspec_kw={'width_ratios':[1.75,1]})
    fig.subplots_adjust(left=.06,right=.98,bottom=.20,top=.76,wspace=.25)
    fig.suptitle('EXP011 · Gemma 31B · 13题五轮训练',fontsize=19,fontweight='bold',x=.06,ha='left',y=.95)
    fig.text(.06,.865,'94条助手回合 × 5轮 = 470次更新   |   4×L4   |   训练loss，无独立验证集',color='#586272',fontsize=11)
    left.plot(xs,ys,color='#AEBAC9',lw=.7,alpha=.65,label='每次更新的原始loss')
    left.plot(xs,smooth,color='#2464BF',lw=2,label='20步移动均值（未加权）')
    for boundary in [94,188,282,376]:left.axvline(boundary,color='#D6DCE4',ls='--',lw=.8)
    left.set(xlabel='更新次数',ylabel='训练loss',xlim=(1,470),ylim=(0,max(ys)*1.08),title='逐步曲线：保留原始波动')
    left.set_xticks([1,94,188,282,376,470]);left.grid(axis='y',alpha=.16)
    left.legend(frameon=False,loc='upper right',fontsize=9)
    right.plot(range(1,6),means,marker='o',ms=7,lw=2.3,color='#147D68')
    right.fill_between(range(1,6),means,0,color='#147D68',alpha=.07)
    for epoch,mean in enumerate(means,1):right.annotate(f'{mean:.4f}',(epoch,mean),xytext=(0,11),textcoords='offset points',ha='center',fontsize=11,color='#116454')
    right.set(xlabel='训练轮数',ylabel='按目标token加权的训练loss',xticks=range(1,6),xlim=(.65,5.35),ylim=(0,max(means)*1.18),title='每轮均值：同一批样本的变化')
    right.grid(axis='y',alpha=.16)
    fig.text(.06,.075,'竖虚线表示每轮结束。样本不同会带来尖峰；移动均值仅展示趋势，每轮loss按被监督token数加权。',fontsize=10,color='#586272')
    fig.savefig(OUT/'training_curve.png',dpi=160,facecolor='white')
    fig.savefig(OUT/'training_curve.svg',facecolor='white')
    plt.close(fig)
    print(json.dumps({k:inspection[k] for k in ['status','epochs','updates','first_to_last_epoch_reduction_percent','epoch4_to_epoch5_reduction_percent','all_tasks_decreased','elapsed_seconds','checkpoint_steps']},indent=2))


if __name__=='__main__':main()
