"""Standalone operator UI bridge to existing scoped conversation and supervision.

The existing operator token is required. Authority/adapter provisioning is exposed
only here, never as a model tool. Every mutation uses exact, expiring durable grants.
"""
import json
import os
import re
import time
import uuid
from pathlib import Path
from threading import Lock
from typing import Literal, cast
from approvals.store import ApprovalStore
from supervision.actions import WorkforceActions
from supervision.adapter_config import build_adapter, load_config
from supervision.assignments import AssignmentStore
from supervision.runtime import Supervisor
from supervision.store import WorkforceStore
from security.private_file import write_private_text
from tools.base import ToolResult


def install_customer_routes(app, agent, authorize):
    from fastapi import Header, HTTPException
    from fastapi.responses import PlainTextResponse
    from pydantic import BaseModel, Field

    owner='default'  # Existing standalone operator, never selected by a browser/model.
    path=Path(agent.settings.data_dir)/'workforce.db'
    approval_store=ApprovalStore(Path(agent.settings.data_dir)/'approvals.db')
    from api.chat_maintenance import install_chat_maintenance
    install_chat_maintenance(app,agent,authorize,approval_store,owner)
    config_lock=Lock()
    notify=lambda workspace:agent.events.publish('workforce_changed',owner=owner,workspace=workspace)
    actions=WorkforceActions(path,lambda:owner,agent.approvals,notify=lambda _,workspace:notify(workspace))

    class ActionIn(BaseModel):
        model_config={'extra':'forbid'}
        workspace:str=Field(default='main',min_length=1,max_length=128)
        action:str=Field(min_length=1,max_length=32)
        payload:dict=Field(default_factory=dict)
        approved_tools:list[str]=Field(default_factory=list,max_length=50)

    class ChatIn(BaseModel):
        model_config={'extra':'forbid'}
        instruction:str=Field(default='',max_length=100000)
        conversation_id:str=Field(min_length=1,max_length=240)
        input_mode:Literal['text','voice']='text'
        task_id:str|None=Field(default=None,max_length=128)
        approved_tools:list[str]=Field(default_factory=list,max_length=50)

    class WorkerCancelIn(BaseModel):
        model_config={'extra':'forbid'}
        worker_id:str=Field(min_length=36,max_length=36)
        approved_tools:list[str]=Field(default_factory=list,max_length=1)

    def approved(tokens, call):
        with agent.approvals.request_scope(tokens,principal=owner,store=approval_store,ttl_seconds=300):
            result=call()
            pending=agent.approvals.pending_requests()
            for item in pending:
                item['approval_token']=approval_store.issue(owner,item['fingerprint'])
                item['expires_in_seconds']=300
        if isinstance(result,ToolResult):
            result={'status':'complete' if result.ok else 'blocked','result':result.output,'error':result.error}
        return {**result,'status':'approval_required' if pending else result.get('status','complete'),
                'approval_required':pending}

    @app.get('/dashboard/customer.js')
    def script():
        return PlainTextResponse((agent.settings.root_dir/'dashboard'/'customer.js').read_text(encoding='utf-8'),media_type='text/javascript')

    @app.get('/v1/customer/conversation')
    def conversation(conversation_id:str,authorization:str|None=Header(default=None)):
        authorize(authorization)
        if not re.fullmatch(r'[A-Za-z0-9._:@+-]{1,240}',conversation_id):raise HTTPException(400,'Invalid conversation identifier')
        return {'messages':agent.conversations.recent(owner,conversation_id,limit=40,char_budget=30000)}

    @app.post('/v1/customer/chat')
    def chat(body:ChatIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        if not re.fullmatch(r'[A-Za-z0-9._:@+-]{1,240}',body.conversation_id):raise HTTPException(400,'Invalid conversation identifier')
        if body.task_id:
            # Resume journaled pending work; never replay the original prompt and
            # already completed external effects when an approval is supplied.
            def call():
                try:outcome=agent.resume_task(body.task_id,owner)
                except (ValueError,PermissionError):
                    raise HTTPException(409,'This task cannot safely resume. Inspect its persisted actions and reconcile uncertain effects before retrying.') from None
                if outcome.get('result'):
                    agent.conversations.ensure(owner,body.conversation_id)
                    agent.conversations.append(owner,body.conversation_id,'assistant',outcome['result'])
                return outcome
        else:
            if not body.instruction.strip():raise HTTPException(400,'Write or dictate a message first')
            if body.instruction.strip().lower()=='/update':
                return {'status':'complete','result':'Use the maintenance confirmation in the standalone web chat for this command.'}
            call=lambda:agent.handle_result(body.instruction,user_id=owner,onboard=False,propose_skill=False,
                                            conversation_id=body.conversation_id)
        return {**approved(body.approved_tools,call),'input_mode':body.input_mode,'conversation_id':body.conversation_id}

    @app.get('/v1/customer/workers')
    def background_workers(authorization:str|None=Header(default=None)):
        authorize(authorization)
        mgr=agent.subagents
        return {'enabled':mgr.enabled,'scheduler_active':mgr.scheduler_active,'workers':mgr.store.owned_status(agent.tasks.path,owner)}

    @app.post('/v1/customer/workers/cancel')
    def cancel_background_worker(body:WorkerCancelIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        mgr=agent.subagents
        worker=mgr.status_of(body.worker_id)
        parent=agent.tasks.get(worker['parent_task_id']) if worker and worker['parent_task_id'] else None
        if not worker or not parent or parent.get('owner')!=owner:
            raise HTTPException(404,'Worker not found')
        if not mgr.scheduler_active:
            raise HTTPException(409,'Stop this worker from the AIBA process that owns the scheduler.')
        if worker['status'] not in {'queued','running'}:
            raise HTTPException(409,'This worker is no longer running or queued.')
        operation={'worker_id':body.worker_id,'parent_task_id':worker['parent_task_id']}
        def run():
            if not agent.approvals.approve_exact('cancel_background_worker',operation,
                    'Stop this exact worker at its next safe boundary. This cannot undo work it already did.'):
                return ToolResult(False,{'operation':operation})
            if not mgr.scheduler_active or not mgr.cancel(body.worker_id):
                return ToolResult(False,error='The worker already stopped or finished. Refresh its status.')
            current=mgr.status_of(body.worker_id)
            state=(current or {}).get('status')
            return ToolResult(True,{'state':state,'operation':operation,
                'message':'Worker cancelled.' if state=='cancelled' else 'Stop requested. Work already underway may finish before the worker stops.'})
        return approved(body.approved_tools,run)

    @app.get('/v1/customer/workforce')
    def workforce(workspace:str='main',authorization:str|None=Header(default=None)):
        authorize(authorization)
        if not 1<=len(workspace.strip())<=128:raise HTTPException(400,'Choose a workspace')
        store=WorkforceStore(path);assignments=AssignmentStore(store);runtime=Supervisor(assignments,agent.approvals)
        config_path=path.parent/'workforce-adapters.json'
        config=load_config(config_path) if config_path.exists() else {}
        agents=store.briefing(owner,workspace)['agents']
        for item in agents:
            entry=config.get(json.dumps([owner,workspace,item['id']],separators=(',',':')))
            item['connection_configured']=entry is not None
            item['credential_available']=bool(entry and (entry.get('type')=='reference' or os.environ.get(entry.get('credential_env',''))))
            item['endpoint']=entry.get('endpoint') if entry else None
        service=getattr(agent,'supervision_service',None)
        permitted=not agent.registry.blocked('workforce_manage',agent.personal.blocked_tools(owner))
        running=bool(service and service.thread and service.thread.is_alive())
        return {'agents':agents,'assignments':assignments.list(owner,workspace),'report':runtime.report(owner,workspace),
                'service_enabled':running and permitted,'management_permitted':permitted,
                'service_configured':bool(getattr(agent.settings,'supervision_enabled',False)),
                'background_authorization_available':bool(running and permitted and service.inbox.cipher.available),
                'observed_at':time.time(),'identity':'Standalone installation owner'}

    @app.post('/v1/customer/workforce')
    def workforce_action(body:ActionIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        if agent.registry.blocked('workforce_manage',agent.personal.blocked_tools(owner)):
            raise HTTPException(403,'Workforce actions are disabled by the current tool policy. Review permissions using the AIBA owner CLI.')
        return approved(body.approved_tools,lambda:actions.act(body.workspace,body.action,body.payload))

    @app.post('/v1/customer/manage')
    def manage(body:ActionIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        fields={'register':({'name','role','adapter','capabilities'},set()),
                'enabled':({'agent_id','enabled'},set()),
                'policy':({'authority','budget_cents','stopped'},set()),
                'stop':(set(),set()),
                'probe':({'agent_id'},set())}
        if body.action not in fields:raise HTTPException(400,'Choose a supported management action')
        payload=json.loads(json.dumps(body.payload,allow_nan=False))
        required,optional=fields[body.action]
        if set(payload)-required-optional or not required<=set(payload) or len(json.dumps(payload))>16000:
            raise HTTPException(400,'Check the management fields')
        if body.action=='register':
            # Validation never contacts a remote endpoint or reads credential bytes.
            build_adapter(payload['adapter'])
            if not isinstance(payload['capabilities'],list):raise HTTPException(400,'Choose documented transport capabilities')
        probe_adapter=None
        if body.action=='probe':
            store=WorkforceStore(path)
            owned=next((a for a in store.agents(owner,body.workspace) if a['id']==payload['agent_id'] and a['enabled']),None)
            if not owned or 'health' not in owned['capabilities']:
                raise HTTPException(409,'This enabled agent must declare a supported health interface first')
            config_path=path.parent/'workforce-adapters.json'
            config=load_config(config_path) if config_path.exists() else {}
            entry=config.get(json.dumps([owner,body.workspace,payload['agent_id']],separators=(',',':')))
            if entry is None:raise HTTPException(409,'Configure this agent connection first')
            probe_adapter=build_adapter(entry)
            if not callable(getattr(probe_adapter,'check_health',None)):
                raise HTTPException(409,'This adapter does not expose a documented health check')
        def apply():
            operation={'owner':owner,'workspace':body.workspace,'action':body.action,'payload':payload}
            if probe_adapter is not None:operation['adapter_binding']=getattr(probe_adapter,'binding',None)
            if not agent.approvals.approve_exact('customer_management',operation,'Review exact agent connection or management authority change'):
                return ToolResult(False,{'operation':operation},error='Review and approve this exact change')
            store=WorkforceStore(path);runtime=Supervisor(AssignmentStore(store),agent.approvals)
            if body.action=='register':
                with config_lock:
                    config_path=path.parent/'workforce-adapters.json'
                    config=load_config(config_path) if config_path.exists() else {}
                    if not isinstance(config,dict) or len(config)>=100:raise HTTPException(409,'Agent configuration needs operator review')
                    aid=store.register(owner,body.workspace,payload['name'],payload['role'],payload['adapter']['type'],payload['capabilities'])
                    config[json.dumps([owner,body.workspace,aid],separators=(',',':'))]=payload['adapter']
                    try:write_private_text(config_path,json.dumps(config))
                    except OSError:
                        store.set_enabled(owner,body.workspace,aid,False)
                        raise
                result={'agent_id':aid,'connection':'Configured; connectivity and capabilities have not yet been independently verified'}
            elif body.action=='enabled':
                store.set_enabled(owner,body.workspace,payload['agent_id'],payload['enabled'])
                result={'enabled':payload['enabled']}
            elif body.action=='probe':
                from supervision.adapters import poll_health, HealthAdapter
                poll_health(store,owner,body.workspace,payload['agent_id'],cast(HealthAdapter,probe_adapter),uuid.uuid4().hex,timeout_seconds=5)
                result={'connectivity':next(a['health'] for a in store.agents(owner,body.workspace) if a['id']==payload['agent_id']),
                        'limitation':'Endpoint connectivity only; task completion and internal activity are not inferred'}
            elif body.action=='policy':
                runtime.policy(owner,body.workspace,**payload);result={'policy':'Saved; sensitive operations still need exact approval'}
            else:result=runtime.emergency_stop(owner,body.workspace)
            notify(body.workspace)
            return ToolResult(True,result,verified=True)
        return approved(body.approved_tools,apply)
