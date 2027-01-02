"""Local operator inventory CLI. Remote agents must not receive shell access."""
import argparse
import json
from pathlib import Path
from supervision.store import WorkforceStore
from supervision.assignments import AssignmentStore
from supervision.runtime import Supervisor
from supervision.reference_adapter import ReferenceAdapter
from supervision.adapter_config import build_adapter, load_config
from approvals.manager import ApprovalManager

def main():
    parser = argparse.ArgumentParser(description='AIBA Chief of Staff workforce inventory')
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--owner', required=True)
    parser.add_argument('--workspace', required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    register = commands.add_parser('register')
    register.add_argument('--name', required=True)
    register.add_argument('--role', required=True)
    register.add_argument('--integration', required=True)
    register.add_argument('--capability', action='append', default=[])
    issue = commands.add_parser('issue-inbox')
    issue.add_argument('agent_id')
    issue.add_argument('--ttl',type=int,default=86400)
    issue.add_argument('--messaging', action='store_true')
    commands.add_parser('briefing')
    disable = commands.add_parser('disable'); disable.add_argument('agent_id')
    objective = commands.add_parser('objective')
    objective.add_argument('--description', required=True)
    objective.add_argument('--priority', type=int, default=3)
    objective.add_argument('--project-reference')
    objective.add_argument('--verified-assignment-target', type=int)
    assign = commands.add_parser('assign')
    assign.add_argument('--objective', required=True); assign.add_argument('--agent', required=True)
    assign.add_argument('--description', required=True)
    assign.add_argument('--criterion', action='append', required=True)
    assign.add_argument('--dependency', action='append', default=[])
    contract = commands.add_parser('contract')
    contract.add_argument('--assignment', required=True)
    mode=contract.add_mutually_exclusive_group(required=True)
    mode.add_argument('--sha256'); mode.add_argument('--owner-review',action='store_true')
    contract.add_argument('--max-cost-cents', type=int, default=0)
    contract.add_argument('--adapter-config', type=Path)
    contract.add_argument('--operation-class',choices=['artifact_only','external_effects'],default='external_effects')
    connected=commands.add_parser('run-connected')
    connected.add_argument('--assignment',required=True)
    connected.add_argument('--adapter-config',type=Path,required=True)
    connected.add_argument('--interactive',action='store_true')
    policy = commands.add_parser('policy')
    policy.add_argument('--authority', type=int, choices=range(1,6), required=True)
    policy.add_argument('--budget-cents', type=int, required=True)
    emergency=commands.add_parser('emergency-stop'); emergency.add_argument('--config',type=Path)
    commands.add_parser('report').add_argument('--brief',action='store_true',help='Show objective progress and the next owner actions in plain language')
    commands.add_parser('monitor'); commands.add_parser('recommend-agent')
    plan=commands.add_parser('plan');plan.add_argument('--assignment');plan.add_argument('--capability',action='append')
    retry=commands.add_parser('retry');retry.add_argument('--assignment',required=True);retry.add_argument('--attempt',required=True)
    deadline=commands.add_parser('deadline')
    deadline.add_argument('--assignment',required=True); deadline.add_argument('--utc-epoch',type=float,required=True)
    run = commands.add_parser('run-reference')
    run.add_argument('--assignment', required=True); run.add_argument('--operation', choices=['copy','uppercase'], required=True)
    run.add_argument('--text', required=True)
    run.add_argument('--interactive', action='store_true', help='Request exact approval in the local terminal')
    approve = commands.add_parser('approve-assignment')
    approve.add_argument('--assignment', required=True)
    approve.add_argument('--ttl', type=int, default=300)
    approve.add_argument('--confirm', action='store_true', required=True, help='Confirm the exact operation reviewed with show-operation')
    show = commands.add_parser('show-operation'); show.add_argument('--assignment', required=True)
    reopen = commands.add_parser('reopen-blocked')
    reopen.add_argument('--assignment', required=True); reopen.add_argument('--attempt', required=True)
    serve = commands.add_parser('serve-reference')
    serve.add_argument('--config', type=Path, required=True)
    serve.add_argument('--interval', type=float, default=5)
    connected_service=commands.add_parser('serve')
    connected_service.add_argument('--config',type=Path,required=True)
    connected_service.add_argument('--interval',type=float,default=5)
    artifacts=commands.add_parser('artifacts')
    artifacts.add_argument('--assignment',required=True)
    artifacts.add_argument('--include-content',action='store_true')
    review=commands.add_parser('review')
    review.add_argument('--assignment',required=True); review.add_argument('--attempt',required=True)
    review.add_argument('--version',type=int,required=True); review.add_argument('--sha256',required=True)
    review.add_argument('--decision',choices=['accepted','rejected','revision_requested'],required=True)
    review.add_argument('--reason',required=True)
    reassign=commands.add_parser('reassign')
    for field in ('assignment','attempt','replacement','reason'):
        reassign.add_argument('--'+field,required=True)
    revision=commands.add_parser('revise')
    revision.add_argument('--assignment',required=True); revision.add_argument('--attempt',required=True)
    for name in ('reconcile','cancel','authorize-deadline-cancel'):
        remote=commands.add_parser(name)
        remote.add_argument('--assignment',required=True); remote.add_argument('--attempt',required=True)
        if name=='authorize-deadline-cancel': remote.add_argument('--deadline',type=float,required=True)
        remote.add_argument('--adapter-config',type=Path,required=True)
    limits=commands.add_parser('workload-limit'); limits.add_argument('--max-active',type=int,required=True)
    requirements=commands.add_parser('requirements'); requirements.add_argument('--assignment',required=True); requirements.add_argument('--capability',action='append',required=True)
    settle=commands.add_parser('settle-cost'); settle.add_argument('--assignment',required=True); settle.add_argument('--attempt',required=True)
    settle.add_argument('--actual-cents',type=int,required=True); settle.add_argument('--evidence',required=True)
    args = parser.parse_args()
    store = WorkforceStore(args.database)
    if args.command == 'register':
        result = {'agent_id': store.register(args.owner,args.workspace,args.name,args.role,args.integration,args.capability)}
    elif args.command == 'issue-inbox':
        from supervision.inbox import issue as issue_credential
        result = {'token':issue_credential(args.database,args.owner,args.workspace,args.agent_id,
                                           ttl=args.ttl,messaging=args.messaging)}
    elif args.command == 'disable':
        store.set_enabled(args.owner,args.workspace,args.agent_id,False); result = {'disabled': args.agent_id}
    elif args.command == 'briefing':
        result = store.briefing(args.owner,args.workspace)
    else:
        ledger = AssignmentStore(store)
        runtime = Supervisor(ledger, ApprovalManager(interactive=getattr(args,'interactive',False)))
        if args.command == 'objective':
            result = {'objective_id':ledger.objective(args.owner,args.workspace,args.description,args.priority,project_reference=args.project_reference,verified_assignment_target=args.verified_assignment_target)}
        elif args.command == 'assign':
            result = {'assignment_id':ledger.assign(args.owner,args.workspace,args.objective,args.agent,args.description,args.criterion,args.dependency)}
        elif args.command == 'contract':
            adapter=build_adapter(load_config(args.adapter_config),path=args.database) if args.adapter_config else None
            runtime.contract(args.owner,args.workspace,args.assignment,args.sha256,args.max_cost_cents,adapter_binding=getattr(adapter,'binding',None),review_mode=args.owner_review,operation_class=args.operation_class)
            result = {'contract':'recorded'}
        elif args.command == 'artifacts':
            result={'artifacts':runtime.artifacts(args.owner,args.workspace,args.assignment,args.include_content)}
        elif args.command == 'review':
            result=runtime.review(args.owner,args.workspace,args.assignment,args.attempt,args.version,args.sha256,args.decision,args.reason,reviewer=args.owner)
        elif args.command == 'reassign':
            result=runtime.reassign(args.owner,args.workspace,args.assignment,args.attempt,args.replacement,args.reason)
        elif args.command == 'revise':
            result=runtime.revise(args.owner,args.workspace,args.assignment,args.attempt)
        elif args.command=='authorize-deadline-cancel':
            adapter=build_adapter(load_config(args.adapter_config),path=args.database)
            result=runtime.authorize_deadline_cancel(args.owner,args.workspace,args.assignment,args.attempt,args.deadline,adapter)
        elif args.command in {'reconcile','cancel'}:
            adapter=build_adapter(load_config(args.adapter_config),path=args.database)
            result=getattr(runtime,args.command)(args.owner,args.workspace,args.assignment,args.attempt,adapter)
        elif args.command == 'policy':
            runtime.policy(args.owner,args.workspace,args.authority,args.budget_cents)
            result = {'policy':'updated'}
        elif args.command == 'emergency-stop':
            adapters={key:build_adapter(value,path=args.database) for key,value in load_config(args.config).items()} if args.config else None
            result = runtime.emergency_stop(args.owner,args.workspace,adapters)
        elif args.command == 'workload-limit':
            runtime.workload_limit(args.owner,args.workspace,args.max_active); result={'workload_limit':args.max_active}
        elif args.command == 'requirements':
            runtime.require_capabilities(args.owner,args.workspace,args.assignment,args.capability); result={'requirements':'recorded'}
        elif args.command == 'settle-cost':
            result=runtime.settle_cost(args.owner,args.workspace,args.assignment,args.attempt,args.actual_cents,args.evidence)
        elif args.command == 'plan':
            result=runtime.plan(args.owner,args.workspace,args.assignment,args.capability)
        elif args.command == 'retry':
            result=runtime.retry(args.owner,args.workspace,args.assignment,args.attempt)
        elif args.command == 'monitor':
            result = {'risks':runtime.monitor(args.owner,args.workspace)}
        elif args.command == 'recommend-agent':
            result = runtime.recommend_agent(args.owner,args.workspace)
        elif args.command == 'deadline':
            runtime.deadline(args.owner,args.workspace,args.assignment,args.utc_epoch)
            result = {'deadline':'recorded'}
        elif args.command == 'show-operation':
            result = runtime.operation(args.owner,args.workspace,args.assignment)
        elif args.command == 'approve-assignment':
            from models.credentials import CredentialCipher
            from supervision.approval_bridge import ApprovalInbox
            result = ApprovalInbox(args.database,CredentialCipher()).issue(runtime,args.owner,args.workspace,args.assignment,args.ttl)
        elif args.command == 'reopen-blocked':
            runtime.reopen_blocked(args.owner,args.workspace,args.assignment,args.attempt)
            result = {'status':'assigned','approval':'fresh exact approval required'}
        elif args.command in {'serve-reference','serve'}:
            import signal
            from threading import Event
            from models.credentials import CredentialCipher
            from supervision.approval_bridge import ApprovalInbox
            cipher=CredentialCipher()
            if not cipher.available: raise ValueError('AIBA_MASTER_KEY required for durable background approvals')
            config=load_config(args.config)
            if not isinstance(config,dict) or len(config)>100: raise ValueError('Bounded reference adapter map required')
            if args.command=='serve-reference' and any(value.get('type','reference')!='reference' for value in config.values()): raise ValueError('Use serve for connected adapters')
            adapters={key:build_adapter(value,path=args.database) for key,value in config.items()}
            stop=Event()
            signal.signal(signal.SIGINT,lambda *_:stop.set())
            signal.signal(signal.SIGTERM,lambda *_:stop.set())
            runtime.run_forever(args.owner,args.workspace,adapters,stop,args.interval,ApprovalInbox(args.database,cipher))
            result={'service':'stopped','external_cancellation':'not claimed'}
        elif args.command == 'run-connected':
            adapter=build_adapter(load_config(args.adapter_config),path=args.database)
            result={'status':runtime.dispatch(args.owner,args.workspace,args.assignment,adapter)}
        elif args.command == 'run-reference':
            result = {'status':runtime.dispatch(args.owner,args.workspace,args.assignment,ReferenceAdapter(args.operation,args.text))}
        else:
            result = runtime.report(args.owner,args.workspace)
    if args.command=='report' and args.brief:
        from supervision.conversation import executive_brief
        print(executive_brief(result))
    else:
        print(json.dumps(result, indent=2))

if __name__ == '__main__': main()
