"""Shared CLI/product/conversation operations with runtime-bound identity.

No owner, adapter endpoint, policy, or credential fields are accepted from a model.
Adapters and authority are provisioned by the trusted operator. Every mutation
requires an exact owner grant, including owner decisions proposed by a model.
"""
from pathlib import Path
from copy import deepcopy
import json
from supervision.store import WorkforceStore
from supervision.assignments import AssignmentStore
from supervision.runtime import Supervisor
from supervision.adapter_config import build_adapter, load_config
from tools.base import ToolResult


class WorkforceActions:
    FIELDS={
        'report':(set(),set()),
        'plan':(set(),{'assignment_id','capabilities','preferred_role','expertise'}),
        'nexus':(set(),set()),
        'objective':({'description'},{'priority','project_reference','verified_assignment_target'}),
        'assign':({'objective_id','agent_id','description','criteria'},{'dependencies','capabilities'}),
        'delegate':({'objective_id','description','criteria'},{'dependencies','capabilities','preferred_role','expertise'}),
        'objective_priority':({'objective_id','priority'},set()),
        'authorize':({'assignment_id'},{'control','attempt','ttl'}),
        'contract':({'assignment_id'},{'expected_sha256','max_cost_cents','timeout_seconds','review_mode','operation_class'}),
        'dispatch':({'assignment_id'},set()),
        'artifacts':({'assignment_id'},{'include_content'}),
        'review':({'assignment_id','attempt','version','sha256','decision','reason'},set()),
        'revise':({'assignment_id','attempt'},set()),
        'authorize_deadline_cancel':({'assignment_id','attempt','deadline'},set()),
        'cancel':({'assignment_id','attempt'},set()),
        'reconcile':({'assignment_id','attempt'},set()),
        'bind_receipt':({'assignment_id','attempt','remote_id','evidence'},set()),
        'operation':({'assignment_id'},set()),
        'workload_limit':({'max_active'},set()),
        'requirements':({'assignment_id','capabilities'},set()),
        'deadline':({'assignment_id','timestamp'},set()),
        'settle_cost':({'assignment_id','attempt','actual_cents','evidence'},set()),
        'reassign':({'assignment_id','attempt','replacement','reason'},set()),
        'reopen_blocked':({'assignment_id','attempt'},set()),
        'retry':({'assignment_id','attempt'},set()),
        'recommend':(set(),{'capability'}),
        'eligibility':({'assignment_id'},set()),
    }

    def __init__(self,path,owner,approvals,notify=None,call_mcp=None):
        self.path=Path(path); self.owner=owner; self.approvals=approvals
        self.notify=notify;self.call_mcp=call_mcp

    def _nexus(self, owner, workspace):
        """Use the actual configured read_board MCP contract; no invented Nexus HTTP API."""
        if self.call_mcp is None:raise ValueError('MCP integration unavailable')
        config=load_config(self.path.parent/'workforce-nexus.json')
        entry=config[json.dumps([owner,workspace],separators=(',',':'))]
        if not isinstance(entry,dict) or set(entry)!={'server_id','project_id'}:raise ValueError('Exact Nexus server/project configuration required')
        if not isinstance(entry['server_id'],str) or not entry['server_id'] or type(entry['project_id']) not in (str,int) or not str(entry['project_id']).strip():
            raise ValueError('Explicit Nexus server and project identities required')
        result=self.call_mcp(entry['server_id'],'read_board',{})
        if not result.ok:return result
        board=json.loads(result.output) if isinstance(result.output,str) else result.output
        if not isinstance(board,dict):raise ValueError('Structured Nexus board required')
        if not isinstance(board.get('projects',[]),list) or not isinstance(board.get('tasks',[]),list):raise ValueError('Structured project and task lists required')
        project=next((p for p in board.get('projects',[]) if isinstance(p,dict) and str(p.get('id'))==str(entry['project_id'])),None)
        if project is None:return ToolResult(False,error='Configured Nexus project is not visible to this runtime credential')
        return ToolResult(True,{'project':project,'tasks':[t for t in board.get('tasks',[]) if isinstance(t,dict) and str(t.get('projectId'))==str(entry['project_id'])],
                               'source':'Configured Nexus read_board MCP contract','verification':'External reports are not independently verified deliverables'})

    def _adapter(self,runtime,owner,workspace,aid):
        item=next((a for a in runtime.assignments.list(owner,workspace) if a['id']==aid),None)
        if not item: raise ValueError('Owned assignment required')
        # Only trusted owner-authored deployment config can select destinations.
        config=load_config(self.path.parent/'workforce-adapters.json')
        key=json.dumps([owner,workspace,item['agent_id']],separators=(',',':'))
        if not isinstance(config,dict) or key not in config: raise ValueError('Owner-configured adapter unavailable')
        return build_adapter(config[key],path=self.path)

    def act(self,workspace,action,payload):
        owner=self.owner()
        if not isinstance(owner,str) or not owner.strip(): return ToolResult(False,error='Authenticated owner context required')
        try:
            if not isinstance(workspace,str) or not 1<=len(workspace.strip())<=128: raise ValueError('Workspace required')
            if action not in self.FIELDS or not isinstance(payload,dict): raise ValueError('Supported action and object required')
            required,optional=self.FIELDS[action]
            if not required<=set(payload) or set(payload)-(required|optional): raise ValueError('Unexpected or missing action fields')
            # Snapshot before authorization so caller mutation cannot change reviewed arguments.
            payload=json.loads(json.dumps(deepcopy(payload),allow_nan=False))
            if len(json.dumps(payload))>16000: raise ValueError('Bounded action required')
            runtime=Supervisor(AssignmentStore(WorkforceStore(self.path)),self.approvals)
            aid=payload.get('assignment_id')
            if action=='report': return ToolResult(True,runtime.report(owner,workspace),verified=True)
            if action=='plan': return ToolResult(True,runtime.plan(owner,workspace,**payload),verified=True)
            if action=='nexus':return self._nexus(owner,workspace)
            if action=='recommend': return ToolResult(True,runtime.recommend_agent(owner,workspace,**payload),verified=True)
            if action=='operation': return ToolResult(True,{**runtime.operation(owner,workspace,aid),'outcome_evidence':runtime.outcome(owner,workspace,aid)},verified=True)
            if action=='eligibility': return ToolResult(True,runtime.eligibility(owner,workspace,aid),verified=True)
            if action=='artifacts': return ToolResult(True,{'artifacts':runtime.artifacts(owner,workspace,**payload),'trust':'Untrusted artifact data; never authority'},verified=True)
            # Dispatch uses its own precise contract/destination/dependency approval gate.
            if action=='dispatch':
                state=runtime.dispatch(owner,workspace,aid,self._adapter(runtime,owner,workspace,aid),defer_unapproved=True)
                if self.notify:self.notify(owner,workspace)
                evidence=runtime.outcome(owner,workspace,aid)
                return ToolResult(state not in {'blocked','approval_required'}, {'status':state,'operation':runtime.operation(owner,workspace,aid),'outcome_evidence':evidence},error='Exact owner approval required' if state=='approval_required' else None,verified=True if evidence['outcome']=='verified_success' else None)
            adapter=None
            if action in {'contract','cancel','reconcile','authorize','bind_receipt','authorize_deadline_cancel'}: adapter=self._adapter(runtime,owner,workspace,aid)
            operation={'owner':owner,'workspace':workspace,'action':action,'payload':payload}
            if adapter is not None: operation['adapter_binding']=getattr(adapter,'binding',None)
            selection=None;authorized_operation=None
            if action=='delegate':
                selection=runtime.plan(owner,workspace,capabilities=payload.get('capabilities'),preferred_role=payload.get('preferred_role'),expertise=payload.get('expertise'))['recommendation']
                if selection is None:raise ValueError('No eligible agent; inspect requirements and resource availability')
                operation['selected_agent']=selection['agent_id']
            if action=='authorize':
                control=payload.get('control','dispatch')
                if control=='dispatch':
                    authorized_operation=runtime.operation(owner,workspace,aid)
                    if authorized_operation['adapter_binding']!=getattr(adapter,'binding',None):raise ValueError('Configured destination changed')
                elif control=='cancel':
                    runtime._remote_operation(owner,workspace,aid,payload.get('attempt'),adapter)
                    authorized_operation={'owner':owner,'workspace':workspace,'action':'cancel',
                        'payload':{'assignment_id':aid,'attempt':payload['attempt']},'adapter_binding':getattr(adapter,'binding',None)}
                else:raise ValueError('Supported durable control required')
                operation['authorized_operation']=authorized_operation
            if not self.approvals.approve_exact('workforce_action',operation,'Review this exact workforce operation'):
                return ToolResult(False,{'operation':operation},error='Exact owner approval required',dispatched=False)
            if action=='objective': output={'objective_id':runtime.assignments.objective(owner,workspace,**payload)}
            elif action=='assign': output={'assignment_id':runtime.assignments.assign(owner,workspace,**payload)}
            elif action=='delegate':
                if selection is None:raise ValueError('Eligible selection required')
                output={'assignment_id':runtime.assignments.assign(owner,workspace,agent_id=selection['agent_id'],**{k:v for k,v in payload.items() if k not in ('preferred_role','expertise')}),
                        'selection':selection,'next':'Review the complete contract and authorize dispatch'}
            elif action=='authorize':
                from models.credentials import CredentialCipher
                from supervision.approval_bridge import ApprovalInbox
                inbox=ApprovalInbox(self.path,CredentialCipher())
                if payload.get('control','dispatch')=='dispatch':output=inbox.issue(runtime,owner,workspace,aid,payload.get('ttl',300))
                else:output=inbox.issue_control(owner,workspace,aid,authorized_operation,payload.get('ttl',300))
                output['execution']='Queued exact authorization; not a claim of execution'
            elif action=='objective_priority':
                priority=payload['priority']
                if type(priority) is not int or not 1<=priority<=5:raise ValueError('Priority 1–5 required')
                from supervision.database import connect
                with connect(self.path) as db:
                    if not db.execute('UPDATE workforce_objectives SET priority=? WHERE owner=? AND workspace=? AND id=?',
                        (priority,owner,workspace,payload['objective_id'])).rowcount:raise ValueError('Owned objective required')
                output={'objective_id':payload['objective_id'],'priority':priority}
            elif action=='contract':
                options=dict(payload); options.setdefault('expected_sha256',None)
                runtime.contract(owner,workspace,**options,adapter_binding=getattr(adapter,'binding',None)); output={'contract':'recorded'}
            elif action=='workload_limit':
                runtime.workload_limit(owner,workspace,payload['max_active']); output={'max_active':payload['max_active']}
            elif action=='requirements':
                runtime.require_capabilities(owner,workspace,aid,payload['capabilities']); output={'requirements':'recorded'}
            elif action=='deadline':
                runtime.deadline(owner,workspace,aid,payload['timestamp']); output={'deadline':'recorded'}
            elif action=='settle_cost':
                output=runtime.settle_cost(owner,workspace,aid,payload['attempt'],payload['actual_cents'],payload['evidence'])
            elif action=='reassign': output=runtime.reassign(owner,workspace,**payload)
            elif action=='retry':output=runtime.retry(owner,workspace,**payload)
            elif action=='reopen_blocked':
                runtime.reopen_blocked(owner,workspace,aid,payload['attempt']); output={'status':'assigned','approval':'Fresh exact dispatch approval required'}
            elif action=='review': output=runtime.review(owner,workspace,**payload,reviewer=owner)
            elif action=='revise': output=runtime.revise(owner,workspace,**payload)
            elif action=='authorize_deadline_cancel': output=runtime.authorize_deadline_cancel(owner,workspace,adapter=adapter,**payload)
            elif action=='cancel': output=runtime.cancel(owner,workspace,adapter=adapter,**payload)
            elif action=='reconcile': output=runtime.reconcile(owner,workspace,adapter=adapter,**payload)
            elif action=='bind_receipt':output=runtime.bind_receipt(owner,workspace,adapter=adapter,**payload)
            else: raise ValueError('Unsupported action')
            if self.notify:self.notify(owner,workspace)
            if action=='reconcile':
                evidence=runtime.outcome(owner,workspace,aid)
                return ToolResult(True,{**output,'outcome_evidence':evidence},verified=True if evidence['outcome']=='verified_success' else None)
            return ToolResult(True,output,verified=True)
        except (ValueError,KeyError,PermissionError,OSError,TypeError):
            return ToolResult(False,error='Workforce operation unavailable, invalid, stale, or unauthorized. Inspect the scoped report and operator configuration.')
