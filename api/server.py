import asyncio,hmac,time,json,os
from collections import defaultdict,deque
from pathlib import Path

from api.version import runtime_version

def create_app(agent):
    try:
        from fastapi import BackgroundTasks,FastAPI,Header,HTTPException,Request,WebSocket,WebSocketDisconnect
        from fastapi.middleware.cors import CORSMiddleware
        from fastapi.exceptions import RequestValidationError
        from fastapi.responses import HTMLResponse,JSONResponse,PlainTextResponse,Response
        from pydantic import BaseModel,Field
    except ImportError as exc:raise RuntimeError('Install API dependencies: pip install -e .[api]') from exc
    version=runtime_version(agent.settings.root_dir)
    app=FastAPI(telemetry={'logs':False,'tracing':False,'metrics':False,'auto_configure':False},title='AIBA Agent API',version=version,docs_url='/docs' if agent.settings.api_token else None)
    telegram=None;whatsapp=None
    if os.getenv('AIBA_TELEGRAM_ENABLED','false').lower() in {'1','true','yes','on'}:
        from connectors import TelegramConnector
        try:telegram=TelegramConnector(agent)
        except ValueError:pass
    if os.getenv('AIBA_WHATSAPP_ENABLED','false').lower() in {'1','true','yes','on'}:
        from connectors import WhatsAppConnector
        try:whatsapp=WhatsAppConnector(agent)
        except ValueError:pass
    @app.on_event('startup')
    def start_connectors():
        if telegram:telegram.start()
    from operations.maintenance import MaintenanceBusy
    @app.exception_handler(MaintenanceBusy)
    async def maintenance_busy(request,exc):return JSONResponse(status_code=409,content={'detail':'Stop all AIBA runtimes and use the offline profile maintenance command.'})
    @app.exception_handler(KeyError)
    async def missing(request,exc):return JSONResponse(status_code=404,content={'detail':'Resource not found'})
    @app.exception_handler(ValueError)
    async def invalid(request,exc):return JSONResponse(status_code=400,content={'detail':'Invalid request. Check the supplied fields and try again.'})
    @app.exception_handler(RequestValidationError)
    async def invalid_fields(request,exc):
        # Pydantic errors can echo raw input, including credentials.
        return JSONResponse(status_code=422,content={'detail':'Request fields failed validation. Check the required field types.'})
    @app.exception_handler(Exception)
    async def unexpected(request,exc):
        crash_id=agent.crashes.capture(exc,{'method':request.method,'path':request.url.path});agent.metrics.increment('http_errors_total',status='500');return JSONResponse(status_code=500,content={'detail':'Internal error','crash_id':crash_id})
    if agent.settings.allowed_origins:
        app.add_middleware(CORSMiddleware,allow_origins=list(agent.settings.allowed_origins),allow_methods=['GET','POST'],allow_headers=['Authorization','Content-Type'])
    hits:dict[str,deque]=defaultdict(deque)
    class TaskIn(BaseModel):
        prompt:str=Field(min_length=1,max_length=100_000)
        background:bool=True
        task_type:str|None=None
        model_id:str|None=None
    class ProviderIn(BaseModel):
        name:str=Field(min_length=1,max_length=100);kind:str;base_url:str|None=None;api_key:str|None=None;api_key_env:str|None=None;enabled:bool=True;priority:int=Field(default=100,ge=0,le=10000);config:dict={}
    class ProviderPatch(BaseModel):
        name:str|None=None;base_url:str|None=None;api_key:str|None=None;api_key_env:str|None=None;enabled:bool|None=None;priority:int|None=Field(default=None,ge=0,le=10000);config:dict|None=None
    class ModelIn(BaseModel):
        provider_id:str;model_id:str=Field(min_length=1,max_length=200);display_name:str|None=None;capabilities:list[str]=['text','tools'];context_window:int|None=None;price_input:float=Field(default=0,ge=0);price_output:float=Field(default=0,ge=0);enabled:bool=True;priority:int=Field(default=100,ge=0,le=10000);metadata:dict={}
    class ModelPatch(BaseModel):
        model_id:str|None=None;display_name:str|None=None;capabilities:list[str]|None=None;context_window:int|None=None;price_input:float|None=Field(default=None,ge=0);price_output:float|None=Field(default=None,ge=0);enabled:bool|None=None;priority:int|None=Field(default=None,ge=0,le=10000);metadata:dict|None=None
    class RuleIn(BaseModel):
        strategy:str='balanced';required_capabilities:list[str]=[];preferred_models:list[str]=[];max_cost_per_million:float|None=Field(default=None,ge=0)
    class SetupProviderIn(BaseModel):
        name:str=Field(min_length=1,max_length=100);kind:str;api_key:str|None=None;base_url:str|None=None;model_id:str=Field(min_length=1,max_length=200);display_name:str|None=None;capabilities:list[str]=['text','tools','code']
    def valid_token(value:str|None)->bool:
        configured=agent.settings.api_token
        return bool(configured and value and value.startswith('Bearer ') and hmac.compare_digest(value[7:],configured))
    def authorize(value:str|None):
        if not valid_token(value):raise HTTPException(401,'Valid bearer token required',headers={'WWW-Authenticate':'Bearer'})
    @app.middleware('http')
    async def limits(request:Request,call_next):
        started=time.monotonic()
        if request.url.path not in {'/health'}:
            key=request.client.host if request.client else 'unknown';now=time.monotonic();q=hits[key]
            while q and q[0]<now-60:q.popleft()
            if len(q)>=agent.settings.rate_limit_per_minute:return JSONResponse(status_code=429,content={'detail':'Too many requests. Please try again in a minute.'},headers={'Retry-After':'60'})
            q.append(now)
        response=await call_next(request);agent.metrics.increment('http_requests_total',method=request.method,status=str(response.status_code),path=request.url.path);agent.metrics.set('last_http_latency_ms',round((time.monotonic()-started)*1000,3));response.headers['X-Content-Type-Options']='nosniff';response.headers['X-Frame-Options']='DENY';response.headers['Referrer-Policy']='no-referrer';return response
    @app.on_event('shutdown')
    def shutdown():
        if telegram:telegram.stop()
        agent.close()
        app.state.closed_cleanly=True
    @app.get('/v1/connectors')
    def connector_status(authorization:str|None=Header(default=None)):
        authorize(authorization)
        return {kind:{'enabled':bool(connector),'mode':mode,'delivery_verified':False,
                      'configuration_error':os.getenv(flag,'false').lower() in {'1','true','yes','on'} and connector is None}
                for kind,connector,mode,flag in [('telegram',telegram,'long_polling','AIBA_TELEGRAM_ENABLED'),
                    ('whatsapp',whatsapp,'cloud_api_webhook','AIBA_WHATSAPP_ENABLED')]}
    @app.get('/v1/connectors/whatsapp/webhook')
    def whatsapp_verify(request:Request):
        if not whatsapp:raise HTTPException(404,'WhatsApp connector is disabled')
        challenge=whatsapp.verify_webhook(request.query_params.get('hub.mode',''),request.query_params.get('hub.verify_token',''),request.query_params.get('hub.challenge',''))
        if challenge is None:raise HTTPException(403,'Webhook verification failed')
        return Response(content=challenge,media_type='text/plain')
    @app.post('/v1/connectors/whatsapp/webhook')
    async def whatsapp_webhook(request:Request,background_tasks:BackgroundTasks,x_hub_signature_256:str|None=Header(default=None)):
        if not whatsapp:raise HTTPException(404,'WhatsApp connector is disabled')
        body=await request.body()
        if not whatsapp.valid_signature(body,x_hub_signature_256):raise HTTPException(401,'Invalid webhook signature')
        try:payload=json.loads(body)
        except json.JSONDecodeError:raise HTTPException(400,'Invalid JSON')
        whatsapp.observe_statuses(payload)
        for sender,text,message_id in whatsapp.extract_messages(payload):background_tasks.add_task(whatsapp.process,sender,text,message_id)
        return {'received':True}
    @app.get('/health')
    def health():return {'ok':True,'version':version,'provider':agent.settings.provider,'sandbox':agent.settings.sandbox_mode,'managed_models':len(agent.providers.list_models(enabled_only=True))}
    @app.get('/ready')
    def ready():
        migrations=agent.migrations.status();ready=all(x['ready'] for x in migrations);return JSONResponse(status_code=200 if ready else 503,content={'ready':ready,'migrations':migrations})
    @app.get('/metrics',response_class=PlainTextResponse)
    def metrics(authorization:str|None=Header(default=None)):authorize(authorization);return PlainTextResponse(agent.metrics.prometheus(),media_type='text/plain; version=0.0.4')
    class GuidedProvider(BaseModel):
        kind:str
        api_key:str|None=None
        base_url:str|None=None
        model:str|None=None
        free:bool=False

    def guided_provider(body):
        from models.management import PROVIDER_PRESETS
        from urllib.parse import urlsplit
        if body.kind not in PROVIDER_PRESETS or (body.free and body.kind not in {'openrouter','groq'}):
            raise HTTPException(400,'Choose an available provider.')
        name,base,_=PROVIDER_PRESETS[body.kind]
        if body.base_url:
            if body.kind not in {'custom','lmstudio','ollama','azure_openai'}:
                raise HTTPException(400,'Use the official provider endpoint.')
            base=body.base_url.rstrip('/')
        if base:
            parsed=urlsplit(base)
            if parsed.username or parsed.password or parsed.query or parsed.fragment or (
                    parsed.scheme!='https' and not (parsed.scheme=='http' and parsed.hostname in {'127.0.0.1','localhost','::1'})):
                raise HTTPException(400,'Use HTTPS for a remote service, or HTTP on localhost.')
        return {'kind':body.kind,'name':name,'base_url':base,'config':{}}

    @app.post('/v1/setup/discover')
    def setup_discover(body:GuidedProvider,authorization:str|None=Header(default=None)):
        authorize(authorization)
        from models.provider import discover_managed_models
        from onboarding.guided import free_models,free_terms,groq_free_models
        from onboarding.providers import _pick_available_model
        provider=guided_provider(body)
        try:
            if body.free:
                rows=groq_free_models(int(time.time()//21600)) if body.kind=='groq' else free_models()
            else:
                rows=discover_managed_models(provider,body.api_key)
        except Exception:
            raise HTTPException(502,'Could not list models. Check your connection, provider key and endpoint, then try again.') from None
        terms={}
        if body.free and body.kind=='groq' and rows:
            terms={'allowance':rows[0]['allowance'],'no_card':None,'source':rows[0].get('source'),
                   'verified_at':rows[0].get('verified_at')}
        elif body.free:
            try:terms=free_terms(int(time.time()//21600))
            except (OSError,ValueError):pass
        return {'terms':terms,'models':rows,'preferred':(rows[0]['id'] if rows else None) if body.free else _pick_available_model(body.kind,rows)}

    @app.post('/v1/setup/verify')
    def setup_verify(body:GuidedProvider,authorization:str|None=Header(default=None)):
        authorize(authorization)
        from models.provider import build_managed_provider
        from onboarding.guided import free_models,groq_free_models
        provider=guided_provider(body)
        if not body.model:raise HTTPException(400,'Choose a model first.')
        if body.free:
            try:available=groq_free_models(int(time.time()//21600)) if body.kind=='groq' else free_models()
            except (RuntimeError,OSError,ValueError):
                raise HTTPException(503,'Could not verify the free catalog. Try again before connecting.') from None
            if body.model not in {m['id'] for m in available}:
                raise HTTPException(409,'This model is no longer listed as free. Refresh the list.')
        probe={'name':'confirm_setup','description':'Confirm that this model can request a tool.',
               'parameters':{'type':'object','properties':{},'additionalProperties':False}}
        try:
            result=build_managed_provider(provider,{'model_id':body.model},body.api_key).complete(
                [{'role':'user','content':'Call confirm_setup once with no arguments.'}],[probe])
        except Exception:
            raise HTTPException(502,'The model did not respond. Check access, available quota and the selected model.') from None
        if not isinstance(result,dict) or result.get('tool')!='confirm_setup' or result.get('type')!='tool_call' or result.get('arguments')!={}:
            raise HTTPException(422,'The model responded but did not use the setup tool. Choose a tool-capable model and retry.')
        pid=agent.providers.upsert_provider(provider['name'],body.kind,base_url=provider['base_url'],api_key=body.api_key)
        mid=agent.providers.upsert_model(pid,body.model,capabilities=['text','tools'])
        agent.providers.health(pid,True)
        from urllib.parse import urlsplit
        local=urlsplit(provider['base_url'] or '').hostname in {'127.0.0.1','localhost','::1'}
        row=next(m for m in agent.providers.list_models() if m['id']==mid)
        agent.providers.update_model(mid,metadata={**row['metadata'],'setup_verified':True,'setup_local':local})
        rule=agent.providers.get_rule('default')
        preferred=[mid]+[m for m in rule['preferred_models'] if m!=mid]
        agent.providers.set_rule('default',strategy=rule['strategy'],required_capabilities=rule['required_capabilities'],
                                 preferred_models=preferred,max_cost_per_million=rule.get('max_cost_per_million'))
        return {'provider':provider['name'],'model':body.model,'verified':True,'local':local}

    @app.get('/v1/setup/connection')
    def setup_connection(authorization:str|None=Header(default=None)):
        authorize(authorization)
        preferred=agent.providers.get_rule('default')['preferred_models']
        for row in agent.providers.list_models(enabled_only=True):
            if (preferred[:1]==[row['id']] and row['metadata'].get('setup_verified') is True
                    and row['provider_health']=='healthy'):
                return {'provider':row['provider_name'],'model':row['model_id'],'verified':True,
                        'local':row['metadata'].get('setup_local') is True}
        return {'verified':False}

    @app.get('/v1/setup/computer')
    def setup_computer(authorization:str|None=Header(default=None)):
        authorize(authorization)
        from onboarding.guided import hardware
        return hardware()

    @app.post('/v1/setup/download')
    def setup_download(body:dict,authorization:str|None=Header(default=None)):
        authorize(authorization)
        from fastapi.responses import StreamingResponse
        from onboarding.guided import hardware,pull
        available=hardware().get('choices')
        choices=available if isinstance(available,list) else []
        if body.get('confirmed') is not True or not isinstance(body.get('model'),str) or body['model'] not in {m['id'] for m in choices}:
            raise HTTPException(400,'Confirm a model that fits this computer before downloading.')
        return StreamingResponse(pull(body['model']),media_type='application/x-ndjson')

    @app.get('/v1/setup/status')
    def setup_status():return agent.setup.status(len(agent.providers.list_providers()))
    @app.post('/v1/setup/provider',status_code=201)
    def setup_provider(body:SetupProviderIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        from onboarding.providers import connect_provider_atomically
        result=connect_provider_atomically(agent.providers,agent.engine.provider,body.kind,body.api_key,body.base_url,body.model_id,body.capabilities,None,body.display_name)
        model=next((m for m in agent.providers.list_models() if m['id']==result['model_row_id']),None)
        return {'provider':agent.providers.get_provider(result['provider_id']),'model':model,'discovery':{'available':result['discovered'],'model_count':result['discovery_model_count'],'selected_model':result['model_id'],'used_fallback':result['used_fallback'],'error':result['discovery_error']}}
    @app.post('/v1/setup/complete')
    def setup_complete(authorization:str|None=Header(default=None)):
        authorize(authorization)
        if not agent.providers.list_providers():raise HTTPException(400,'Connect at least one provider before finishing setup')
        return agent.setup.complete()
    @app.get('/v1/diagnostics')
    def diagnostics(authorization:str|None=Header(default=None)):authorize(authorization);return agent.doctor.run(check_port=False)
    @app.post('/v1/diagnostics/browser')
    def browser_readiness(authorization: str | None = Header(default=None)):
        authorize(authorization)
        blocked=agent.personal.blocked_tools('default')
        for name in ('browser_status','browser_open','browser_state','browser_page_text'):
            if agent.registry.blocked(name,blocked) or agent.policy.check_tool(name).requires_approval:
                raise HTTPException(403,'Enable the read-only browser checks in the owner tool policy, or run the explicit browser diagnostic locally.')
        from diagnostics.browser_readiness import verify_public_browser
        return verify_public_browser()
    @app.get('/v1/capabilities')
    def capabilities(session_user:str='default',session_limit:int=30,activity_limit:int=25,authorization:str|None=Header(default=None)):
        """Capability-management overview for the dashboard (Phase 11).

        One bounded, read-only snapshot: per-tool readiness (registry +
        permissions + feature flags + optional deps), feature-flag state,
        computer-node state, recent sessions, internal subagent (worker)
        counts, MCP availability, and a small recent tool-activity tail.
        """
        authorize(authorization)
        from diagnostics.capability_state import snapshot
        return snapshot(
            agent,
            user=session_user or 'default',
            session_limit=max(1, min(int(session_limit), 200)),
            activity_limit=max(1, min(int(activity_limit), 200)),
        )
    @app.get('/v1/operations')
    def operations(authorization:str|None=Header(default=None)):authorize(authorization);return {'migrations':agent.migrations.status(),'backups':agent.backups.list(),'metrics':agent.metrics.snapshot()}
    @app.post('/v1/backups',status_code=201)
    def create_backup(authorization:str|None=Header(default=None)):authorize(authorization);return agent.backups.create('API backup')
    @app.post('/v1/backups/{backup_id}/verify')
    def verify_backup(backup_id:str,authorization:str|None=Header(default=None)):authorize(authorization);return agent.backups.verify(backup_id)
    @app.get('/v1/updates')
    def update_status(authorization:str|None=Header(default=None)):authorize(authorization);return agent.updates.status()
    @app.post('/v1/updates/check')
    def update_check(authorization:str|None=Header(default=None)):authorize(authorization);return agent.updates.check()
    @app.post('/v1/updates/stage')
    def update_stage(authorization:str|None=Header(default=None)):authorize(authorization);return agent.updates.stage()
    @app.get('/v1/deploy/options')
    def deploy_options(authorization:str|None=Header(default=None)):
        authorize(authorization);path=agent.settings.root_dir/'deployment'/'vps.json';options=json.loads(path.read_text());release_url=os.getenv('AIBA_RELEASE_URL','');release_sha=os.getenv('AIBA_RELEASE_SHA256','');configured=bool(release_url and release_sha)
        for item in options:item['ready']=configured;item['cloud_init_url']='/v1/deploy/cloud-init' if configured else None
        return {'configured':configured,'options':options,'message':None if configured else 'Set AIBA_RELEASE_URL and AIBA_RELEASE_SHA256 after publishing the GitHub Release to enable one-click VPS user-data.'}
    @app.get('/v1/deploy/cloud-init',response_class=PlainTextResponse)
    def cloud_init(authorization:str|None=Header(default=None)):
        authorize(authorization);release_url=os.getenv('AIBA_RELEASE_URL','');release_sha=os.getenv('AIBA_RELEASE_SHA256','')
        if not release_url or not release_sha:raise HTTPException(409,'Release URL and checksum are not configured')
        template=(agent.settings.root_dir/'deployment'/'cloud-init.sh').read_text();return PlainTextResponse(template.replace('{{AIBA_RELEASE_URL}}',release_url).replace('{{AIBA_RELEASE_SHA256}}',release_sha),headers={'Content-Disposition':'attachment; filename="aiba-cloud-init.sh"'})
    @app.post('/v1/tasks',status_code=202)
    def task(body:TaskIn,authorization:str|None=Header(default=None)):
        authorize(authorization)
        if body.background:return {'job_id':agent.queue.enqueue('agent_task',{'prompt':body.prompt,'task_type':body.task_type,'manual_model_id':body.model_id}),'status':'queued'}
        outcome=agent.handle_result(body.prompt,task_type=body.task_type,manual_model_id=body.model_id) if hasattr(agent,'handle_result') else {'status':'complete','result':agent.handle(body.prompt,task_type=body.task_type,manual_model_id=body.model_id)}
        return {**outcome,'route':agent.engine.provider.last_route}
    @app.post('/v1/jobs/{job_id}/cancel')
    def cancel_job(job_id:str,authorization:str|None=Header(default=None)):
        authorize(authorization)
        return {'cancelled':agent.queue.cancel(job_id),'note':'Queued work is prevented; already-running external actions cannot be undone.'}
    @app.get('/v1/jobs/{job_id}')
    def job(job_id:str,authorization:str|None=Header(default=None)):
        authorize(authorization);item=agent.queue.get(job_id)
        if not item:raise HTTPException(404,'Not found')
        return item
    @app.get('/v1/tasks/{task_id}')
    def task_status(task_id:str,authorization:str|None=Header(default=None)):
        authorize(authorization);item=agent.tasks.get(task_id)
        if not item:raise HTTPException(404,'Not found')
        item['plan']=agent.tasks.plan(task_id)
        item['actions']=agent.tasks.actions(task_id)
        return item
    class ResumeIn(BaseModel):
        owner: str = Field(min_length=1, max_length=200)
    @app.post('/v1/tasks/{task_id}/resume')
    def resume_task(task_id: str, body: ResumeIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return agent.resume_task(task_id,body.owner)
    class ReconcileIn(BaseModel):
        owner: str = Field(min_length=1,max_length=200)
        index: int = Field(ge=0,le=19)
        fingerprint: str = Field(min_length=64,max_length=64)
        resolution: str
        attempt: str | None = Field(default=None,min_length=32,max_length=32)
    @app.post('/v1/tasks/{task_id}/reconcile-step')
    def reconcile_step(task_id: str, body: ReconcileIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return {'plan':agent.tasks.reconcile_step(task_id,body.owner,body.index,body.fingerprint,body.resolution,body.attempt)}
    class ActionReconcileIn(BaseModel):
        owner: str = Field(min_length=1,max_length=200)
        fingerprint: str = Field(min_length=64,max_length=64)
        resolution: str
        attempt: str = Field(min_length=32,max_length=32)
    @app.post('/v1/tasks/{task_id}/reconcile-action')
    def reconcile_action(task_id: str, body: ActionReconcileIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return {'actions':agent.tasks.reconcile_action(task_id,body.owner,body.fingerprint,body.resolution,body.attempt)}
    class SkillReviewIn(BaseModel):
        steps: list[dict] = Field(min_length=1, max_length=100)
        feedback: str = Field(default='', max_length=5000)
        version: str = '0.1.0'
    class SkillEvidenceIn(BaseModel):
        owner: str = Field(min_length=1, max_length=200)
        feedback: str = Field(default='', max_length=5000)
    class TaskFeedbackIn(BaseModel):
        owner: str = Field(min_length=1,max_length=200)
        workflow_id: str = Field(min_length=1,max_length=100)
        accepted: bool
        note: str = Field(default='',max_length=5000)
    @app.post('/v1/tasks/{task_id}/feedback')
    def task_feedback(task_id: str, body: TaskFeedbackIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return agent.tasks.feedback(task_id,body.owner,body.workflow_id,body.accepted,body.note)
    @app.post('/v1/tasks/{task_id}/propose-workflow')
    def propose_workflow(task_id: str, body: SkillEvidenceIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        path=agent.improver.propose_from_outcomes(task_id, agent.tasks, body.owner, body.feedback)
        return {'proposal_id':path.stem, 'status':'requires_review', 'executable':False}
    class SkillInstallIn(BaseModel):
        review_digest: str = Field(min_length=64, max_length=64)
    @app.post('/v1/skill-proposals/{task_id}/review')
    def review_skill(task_id: str, body: SkillReviewIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        return agent.improver.review(task_id, body.steps, agent.registry, body.feedback, body.version)
    @app.post('/v1/skill-proposals/{task_id}/install')
    def install_skill(task_id: str, body: SkillInstallIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        skill = agent.improver.approve(agent.improver._path(task_id), body.review_digest)
        return {'name': skill.name, 'version': skill.version, 'status': 'installed'}
    @app.get('/v1/skills')
    def skills(authorization:str|None=Header(default=None)):authorize(authorization);return agent.skills.list()
    @app.get('/v1/skills/{name}/outcomes')
    def skill_outcomes(name: str, owner: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        if agent.skills.outcomes is None:raise HTTPException(503,'Skill outcome store unavailable')
        return {'owner':owner,'name':name,'versions':agent.skills.outcomes.summary(owner,name)}
    class SkillCompareIn(BaseModel):
        owner: str = Field(min_length=1)
        baseline_digest: str = Field(min_length=64,max_length=64)
        candidate_digest: str = Field(min_length=64,max_length=64)
    @app.post('/v1/skills/{name}/compare')
    def skill_comparison(name: str, body: SkillCompareIn, authorization: str | None = Header(default=None)):
        authorize(authorization)
        if agent.skills.outcomes is None:raise HTTPException(503,'Skill outcome store unavailable')
        return agent.skills.outcomes.compare(body.owner,name,body.baseline_digest,body.candidate_digest)
    @app.get('/v1/providers/presets')
    def provider_presets(authorization:str|None=Header(default=None)):authorize(authorization);return agent.providers.presets()
    @app.get('/v1/providers')
    def providers(authorization:str|None=Header(default=None)):authorize(authorization);return agent.providers.list_providers()
    @app.post('/v1/providers',status_code=201)
    def add_provider(body:ProviderIn,authorization:str|None=Header(default=None)):
        authorize(authorization);i=agent.providers.add_provider(**body.model_dump());return agent.providers.get_provider(i)
    @app.patch('/v1/providers/{provider_id}')
    def update_provider(provider_id:str,body:ProviderPatch,authorization:str|None=Header(default=None)):
        authorize(authorization);agent.providers.update_provider(provider_id,**body.model_dump(exclude_unset=True));return agent.providers.get_provider(provider_id)
    @app.delete('/v1/providers/{provider_id}',status_code=204)
    def delete_provider(provider_id:str,authorization:str|None=Header(default=None)):authorize(authorization);agent.providers.delete_provider(provider_id)
    @app.post('/v1/providers/{provider_id}/test')
    def test_provider(provider_id:str,authorization:str|None=Header(default=None)):authorize(authorization);return agent.engine.provider.test_provider(provider_id)
    @app.get('/v1/providers/{provider_id}/discover-models')
    def discover_models(provider_id:str,authorization:str|None=Header(default=None)):authorize(authorization);return agent.engine.provider.discover_models(provider_id)
    @app.get('/v1/models')
    def models(authorization:str|None=Header(default=None)):authorize(authorization);return agent.providers.list_models()
    @app.post('/v1/models',status_code=201)
    def add_model(body:ModelIn,authorization:str|None=Header(default=None)):
        authorize(authorization);i=agent.providers.add_model(**body.model_dump());return next(x for x in agent.providers.list_models() if x['id']==i)
    @app.patch('/v1/models/{model_id}')
    def update_model(model_id:str,body:ModelPatch,authorization:str|None=Header(default=None)):
        authorize(authorization);agent.providers.update_model(model_id,**body.model_dump(exclude_unset=True));return next(x for x in agent.providers.list_models() if x['id']==model_id)
    @app.delete('/v1/models/{model_id}',status_code=204)
    def delete_model(model_id:str,authorization:str|None=Header(default=None)):authorize(authorization);agent.providers.delete_model(model_id)
    @app.get('/v1/routing/rules')
    def rules(authorization:str|None=Header(default=None)):authorize(authorization);return agent.providers.list_rules()
    @app.put('/v1/routing/rules/{task_type}')
    def set_rule(task_type:str,body:RuleIn,authorization:str|None=Header(default=None)):
        authorize(authorization);agent.providers.set_rule(task_type,**body.model_dump());return agent.providers.get_rule(task_type)
    @app.get('/v1/routing/preview')
    def route_preview(task_type:str='default',model_id:str|None=None,authorization:str|None=Header(default=None)):
        authorize(authorization);return {'task_type':task_type,'candidates':[{k:m[k] for k in ('id','provider_name','model_id','capabilities','price_input','price_output','provider_health')} for m in agent.engine.provider.candidates(task_type,model_id)]}
    @app.get('/v1/usage')
    def usage(days:int=30,authorization:str|None=Header(default=None)):authorize(authorization);return agent.providers.usage_summary(max(1,min(days,365)))
    from api.customer import install_customer_routes
    install_customer_routes(app,agent,authorize)
    @app.get('/setup',response_class=HTMLResponse)
    def setup_page():return (agent.settings.root_dir/'dashboard'/'setup.html').read_text(encoding='utf-8')
    @app.get('/',response_class=HTMLResponse)
    def dashboard():
        status=agent.setup.status(len(agent.providers.list_providers()));name='index.html' if status['complete'] else 'setup.html';return (agent.settings.root_dir/'dashboard'/name).read_text(encoding='utf-8')
    @app.websocket('/v1/events')
    async def events(ws:WebSocket):
        token=ws.headers.get('authorization') or ('Bearer '+ws.query_params.get('token','') if ws.query_params.get('token') else None)
        if not valid_token(token):await ws.close(code=4401);return
        await ws.accept();q:asyncio.Queue=asyncio.Queue(maxsize=100);loop=asyncio.get_running_loop()
        def handler(event):
            def put():
                if not q.full():q.put_nowait(event)
            loop.call_soon_threadsafe(put)
        agent.events.subscribe('*',handler)
        try:
            while True:await ws.send_json(await q.get())
        except WebSocketDisconnect:return
    return app

def run_server(agent,host=None,port=None,*,launcher_boot=None):
    try:import uvicorn
    except ImportError as exc:raise RuntimeError('Install API dependencies: pip install -e .[api]') from exc
    host=host or agent.settings.api_host;port=port or agent.settings.api_port
    if host not in {'127.0.0.1','localhost','::1'} and not agent.settings.api_token:raise RuntimeError('AIBA_API_TOKEN is required when exposing the API beyond localhost')
    from updates.chat_maintenance import ChatMaintenance, valid_boot
    app=create_app(agent)
    server=uvicorn.Server(uvicorn.Config(app,host=host,port=port,proxy_headers=False,server_header=False))
    # A direct server process cannot restart itself; only the native launcher
    # supplies a per-child marker and handles the fixed exit codes.
    if valid_boot(launcher_boot):
        app.state.chat_maintenance=ChatMaintenance(agent.settings,launcher_boot,lambda:setattr(server,'should_exit',True))
    server.run()
    maintenance=getattr(app.state,'chat_maintenance',None)
    if maintenance and maintenance.exit_code:
        return maintenance.exit_code if getattr(app.state,'closed_cleanly',False) else 1
    return 0
