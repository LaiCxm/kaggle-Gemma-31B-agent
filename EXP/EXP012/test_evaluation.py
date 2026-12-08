"""CPU-only checks of cohort, no-budget policy, counting and failure handling."""
import ast
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('evaluation',HERE/'evaluate.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)


class FakeClient:
    def __init__(self, replies):
        self.replies=iter(replies);self.kwargs=[]
        self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))
    def create(self, **kwargs):
        self.kwargs.append(deepcopy(kwargs))
        response=next(self.replies)
        if isinstance(response,Exception):raise response
        return SimpleNamespace(model_dump=lambda **_:response)


def response(*names, finish='tool_calls'):
    calls=[{'id':f'call{i}', 'type':'function',
            'function':{'name':name,'arguments':'{}'}} for i,name in enumerate(names)]
    return {'choices':[{'message':{'role':'assistant','content':'','tool_calls':calls},'finish_reason':finish}],
            'usage':{'prompt_tokens':10,'completion_tokens':2,'total_tokens':12}}


def record():
    return dict(model_requests=0,model_turns=0,tool_calls=0,model_seconds=0.,tool_seconds=0.,
                prompt_tokens=0,completion_tokens=0,total_tokens=0)


class EvaluationTests(unittest.TestCase):
    def test_eight_unique_disjoint_tasks(self):
        tasks=ev.selected_tasks(HERE.parents[1]/'.kaggle_data/tasks.jsonl')
        train=json.loads((HERE.parent/'EXP011/config/child-exp000.json').read_text())
        self.assertEqual(len(tasks),8)
        self.assertFalse(set(ev.TASK_IDS)&set(train['instance_ids']))
        for row in tasks:
            self.assertEqual(set(row),set(ev.PUBLIC_KEYS))
            self.assertNotIn('patch',row);self.assertNotIn('test_patch',row)

    def test_missing_and_duplicate_cohort_rejected(self):
        rows=ev.selected_tasks(HERE.parents[1]/'.kaggle_data/tasks.jsonl')
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'tasks.jsonl'
            for bad in (rows[:-1],rows+[rows[0]]):
                path.write_text('\n'.join(map(json.dumps,bad)),encoding='utf-8')
                with self.assertRaises(ValueError):ev.selected_tasks(path)

    def test_official_pass_and_failure_boundaries(self):
        self.assertEqual(ev.verdict('diff',True,0),'PASS')
        for values in (('',True,0),('diff',False,0),('diff',False,1),('diff',True,1)):
            self.assertEqual(ev.verdict(*values),'FAIL')
        self.assertEqual(ev.verdict('diff',False,-1),'ERROR')

    def test_fixed_denominator_missing_errors_not_dropped(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.assertEqual(ev.summarize(root)['success_fraction'],0)
            for i,status in enumerate(['PASS','PASS','FAIL','ERROR']):
                ev.save(root/'records'/f'{ev.TASK_IDS[i]}.json',dict(instance_id=ev.TASK_IDS[i],status=status))
            actual=ev.summarize(root)
            self.assertEqual(actual['success_fraction'],.25)
            self.assertEqual(actual['completed_tasks'],4)
            self.assertEqual(len(actual['remaining']),4)

    def test_all_pass_and_all_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for status,score in [('PASS',1.),('FAIL',0.)]:
                for iid in ev.TASK_IDS:
                    ev.save(root/'records'/f'{iid}.json',dict(instance_id=iid,status=status))
                self.assertEqual(ev.summarize(root)['success_fraction'],score)
                self.assertEqual(ev.summarize(root)['status'],'COMPLETE')

    def test_malformed_or_unknown_tool_returns_observation(self):
        for name,args in [('bogus','{}'),('read_file','{'),('read_file','[]')]:
            answer=ev.dispatch({},dict(function=dict(name=name,arguments=args)))
            self.assertEqual(answer['status'],'error')

    def run_conversation(self,replies,toolset,submitted):
        with tempfile.TemporaryDirectory() as temp:
            client=FakeClient(replies);metrics=record()
            history=ev.conversation(client,{'repo':'test/repo','problem_statement':'repair'},toolset,
                                     submitted,Path(temp)/'events.jsonl',metrics,lambda:None)
            events=[json.loads(s) for s in (Path(temp)/'events.jsonl').read_text(encoding='utf-8').splitlines()]
            return client,metrics,history,events

    def test_submission_terminal_and_counts_all_attempts(self):
        state={'submitted':False}
        def submit():state['submitted']=True;return {'status':'ok'}
        def forbidden():raise AssertionError('Tool after submit must not execute')
        client,stats,history,events=self.run_conversation(
            [response('unknown'),response('submit_patch','forbidden')],
            {'submit_patch':submit,'forbidden':forbidden},lambda:state['submitted'])
        self.assertEqual(stats['model_turns'],2);self.assertEqual(stats['tool_calls'],2)
        self.assertEqual(stats['termination'],'submit_patch')
        self.assertEqual(len([e for e in events if e['type']=='tool_started']),2)
        self.assertEqual(stats['total_tokens'],24)
        self.assertEqual(history[-1]['role'],'tool')
        for kwargs in client.kwargs:
            for key in ('max_tokens','max_completion_tokens','timeout','stop'):
                self.assertNotIn(key,kwargs)

    def test_more_than_100_turns_and_40_tools_not_cut_off(self):
        state={'submitted':False}
        def submit():state['submitted']=True;return {'status':'ok'}
        _,stats,_,_=self.run_conversation([response('noop') for _ in range(105)]+[response('submit_patch')],
            {'noop':lambda:{'status':'ok'},'submit_patch':submit},lambda:state['submitted'])
        self.assertEqual(stats['model_turns'],106);self.assertEqual(stats['tool_calls'],106)

    def test_context_end_is_not_success(self):
        _,stats,_,_=self.run_conversation([response(finish='length')],{},lambda:False)
        self.assertEqual(stats['termination'],'context_or_generation_limit')
        self.assertEqual(stats['tool_calls'],0)

    def test_no_hidden_loop_or_timeout_defaults(self):
        source=(HERE/'evaluate.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        workers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='worker']
        self.assertEqual(len(workers),1)
        self.assertIn('SubprocessManager(timeout_seconds=None)',source)
        self.assertIn('EvaluationBudget(time_minutes=None)',source)
        self.assertIn('HarnessLimits(command_timeout_seconds=None, verification_timeout_seconds=None)',source)
        self.assertIn("timeout=None, max_retries=0",source)
        self.assertNotIn('run_agent_sandbox(',source)
        self.assertNotIn('max_tool_calls=40',source)

    def test_atomic_record_previous_survives_failed_replacement(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'record.json';ev.save(path,{'status':'PASS'})
            with self.assertRaises(TypeError):ev.save(path,{'bad':object()})
            self.assertEqual(json.loads(path.read_text())['status'],'PASS')

    def test_build_exact_sources_and_training_policy(self):
        import build_kernel
        manifest=build_kernel.build()
        self.assertEqual(manifest['training_overlap'],[])
        policy=json.loads((HERE/'policy.json').read_text())
        with (HERE.parent/'EXP011/data/exp011-source.jsonl').open(encoding='utf-8') as stream:
            row=json.loads(stream.readline())
        self.assertEqual(policy,{'system':row['prompt'][0]['content'],'tools':row['tools']})
        meta=json.loads((HERE/'kernel/kernel-metadata.json').read_text())
        self.assertEqual(meta['machine_shape'],'NvidiaL4')
        self.assertEqual(meta['kernel_sources'],['laicxm/exp011-31b-easy13-lora-5ep/1'])
        self.assertFalse(meta['enable_internet'])


if __name__=='__main__':unittest.main(verbosity=2)
