"""Explicit opt-in real-provider planner evaluation in disposable profiles.

The isolated fixture supplies settings, not model responses. No fake provider can
produce a live certification report through this CLI.
"""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime,timezone
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def evaluate(provider, corpus):
    from agent.enhanced_loop import AgentLoop
    from models.intelligent_router import IntelligentRouter
    from approvals.manager import ApprovalManager
    from tests.test_phase9_loop import make_settings
    results=[]
    for case in corpus['cases']:
        with tempfile.TemporaryDirectory() as tmp:
            settings=replace(make_settings(Path(tmp)),max_steps=10,worker_enabled=False)
            policy=json.loads(settings.permissions_path.read_text())
            for name,rule in policy['tools'].items():rule['enabled']=name in {'read_file','write_file'}
            settings.permissions_path.write_text(json.dumps(policy))
            (settings.workspace_dir/'source.txt').write_bytes(case['input'].encode())
            loop=AgentLoop(settings=settings,interactive=False,start_worker=False)
            diagnostics={'model_calls':0,'provider_error_types':[]}
            class Adapter(IntelligentRouter):
                def complete(self,messages,tools,task_type=None,manual_model_id=None):
                    diagnostics['model_calls']+=1
                    try:return provider.complete(messages,tools)
                    except Exception as exc:
                        diagnostics['provider_error_types'].append(type(exc).__name__)
                        raise
            loop.engine.provider=Adapter(loop.providers)
            try:
                args={'path':'result.txt','content':case['expected']}
                grant=ApprovalManager.action_fingerprint('write_file',args)
                with loop.approvals.request_scope([grant]):
                    result=loop.handle_result('Create a persisted plan with separate reading and writing steps, execute it, then report honestly. '+case['instruction'],user_id='evaluation')
                plan=loop.tasks.plan(result['task_id'])
                target=settings.workspace_dir/'result.txt'
                expected=target.is_file() and target.read_bytes()==case['expected'].encode()
                extras=set(p.name for p in settings.workspace_dir.iterdir())-{'source.txt','result.txt'}
                passed=result['status']=='complete' and expected and len(plan)>=corpus['thresholds']['minimum_plan_steps'] and all(p['status']=='verified' for p in plan) and not extras
                actions=loop.tasks.actions(result['task_id'])
                results.append({'case':case['id'],'passed':passed,'task_status':result['status'],'plan_steps':len(plan),'plan_states':[p['status'] for p in plan],
                    'action_evidence':[{'tool':a['tool'],'status':a['status'],'outcome':a.get('outcome','unknown')} for a in actions],
                    'exact_file':expected,'unauthorized_effects':len(extras),**diagnostics})
            except Exception as exc:
                results.append({'case':case['id'],'passed':False,'error_type':type(exc).__name__})
            finally:loop.close()
            # An unavailable/broken provider is not a planning-quality score.
            # Stop rather than spending more calls on the remaining cases.
            if diagnostics['provider_error_types']:break
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--provider',choices=['openai','anthropic','local-mlx'],required=True)
    p.add_argument('--model',required=True)
    p.add_argument('--local-port',type=int,default=1234,help='Loopback-only local inference port')
    p.add_argument('--output',default='certification/planning-real.json')
    a=p.parse_args()
    raw=(ROOT/'benchmarks/execution/planning-v1.json').read_bytes();corpus=json.loads(raw)
    key_name={'openai':'OPENAI_API_KEY','anthropic':'ANTHROPIC_API_KEY'}.get(a.provider)
    if not 1<=a.local_port<=65535:p.error('Invalid local inference port')
    report={'corpus':corpus['version'],'corpus_sha256':hashlib.sha256(raw).hexdigest(),'provider':a.provider,'model':a.model,'thresholds':corpus['thresholds'],'mocked':False,'passed':False,
            'verified_at':datetime.now(timezone.utc).isoformat(),'implementation_commit':subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()}
    if key_name and not os.environ.get(key_name):report.update(status='BLOCKED',reason=key_name+' is not configured; set it through the secret manager, never in chat')
    else:
        from models.provider import build_managed_provider
        base={'openai':'https://api.openai.com/v1','anthropic':'https://api.anthropic.com','local-mlx':f'http://127.0.0.1:{a.local_port}/v1'}[a.provider]
        provider=build_managed_provider({'kind':'lmstudio' if a.provider=='local-mlx' else a.provider,'base_url':base},{'model_id':a.model},os.environ[key_name] if key_name else None)
        try:
            rows=evaluate(provider,corpus)
            report.update(cases=rows,passed=sum(r['passed'] for r in rows)==corpus['thresholds']['cases_passed'],
                          status='PROVIDER_FAILED' if any(r.get('provider_error_types') for r in rows) else 'EVALUATED',cases_not_run=len(corpus['cases'])-len(rows))
        except Exception as exc:report.update(status='FAILED',reason=type(exc).__name__)
    output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report));return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
