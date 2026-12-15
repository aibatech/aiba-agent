import hmac
import os
import re
from typing import Literal
from pathlib import Path
from approvals.store import ApprovalStore

from api.version import runtime_version

_USER_RE = re.compile(r"^[A-Za-z0-9._:@+-]{1,200}$")
_CONVERSATION_RE = re.compile(r"^[A-Za-z0-9._:@+-]{1,240}$")


def _principal(raw: str | None) -> str:
    value = (raw or "").strip()
    if not value or not _USER_RE.fullmatch(value):
        raise ValueError("A valid X-AIBA-User-ID is required")
    return f"product:{value}"


def create_product_app(agent, bridge_token: str | None = None, approval_store=None):
    """Internal server-to-server execution API for AskAIBA web/mobile.

    The API stack stays an optional dependency: importing AIBA core (including
    MCP-only installs and test suites) must not require FastAPI/Pydantic. The
    request model is defined after the lazy imports, and because this module does
    not postpone annotation evaluation FastAPI receives the concrete model class
    rather than an unresolved local ForwardRef.
    """
    try:
        from fastapi import FastAPI, Header, HTTPException
        from pydantic import BaseModel, Field
        from fastapi.exceptions import RequestValidationError
        from fastapi.responses import JSONResponse
    except ImportError as exc:  # pragma: no cover - exercised by install diagnostics
        raise RuntimeError("Install API dependencies: pip install -e '.[api]'") from exc

    class ProductExecuteIn(BaseModel):
        """Validated execution envelope shared by AskAIBA text and voice clients."""

        instruction: str = Field(min_length=1, max_length=100_000)
        input_mode: Literal["text", "voice"] = "text"
        conversation_id: str | None = Field(default=None, max_length=240)
        task_type: str | None = None
        model_id: str | None = None
        approved_tools: list[str] = Field(default_factory=list, max_length=50)

    token = bridge_token or os.getenv("AIBA_PRODUCT_BRIDGE_TOKEN", "")
    if not token:
        raise RuntimeError("AIBA_PRODUCT_BRIDGE_TOKEN is required for the product bridge")

    if approval_store is None:
        data_dir = getattr(getattr(agent, "settings", None), "data_dir", None)
        if data_dir is None:
            raise RuntimeError("A persistent approval store is required")
        approval_store = ApprovalStore(Path(data_dir) / "approvals.db")

    version = runtime_version(getattr(getattr(agent, "settings", None), "root_dir", None))
    app = FastAPI(telemetry={'logs':False,'tracing':False,'metrics':False,'auto_configure':False},title="AIBA Product Execution Bridge", version=version,
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(RequestValidationError)
    async def invalid_fields(request, exc):
        return JSONResponse(status_code=422,content={'detail':'Request fields failed validation. Check the required field types.'})

    def authorize(value: str | None) -> None:
        if not value or not value.startswith("Bearer ") or not hmac.compare_digest(value[7:], token):
            raise HTTPException(401, "Valid product bridge token required")

    def user_from_header(value: str | None) -> str:
        try:
            return _principal(value)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/health")
    def health():
        return {"ok": True, "version": version, "role": "internal_product_execution_bridge"}

    @app.get("/v1/product/capabilities")
    def capabilities(authorization: str | None = Header(default=None),
                     x_aiba_user_id: str | None = Header(default=None, alias="X-AIBA-User-ID")):
        authorize(authorization)
        user_from_header(x_aiba_user_id)
        return {"capabilities": agent.capability_report()}

    @app.post("/v1/product/execute")
    def execute(body: ProductExecuteIn,
                authorization: str | None = Header(default=None),
                x_aiba_user_id: str | None = Header(default=None, alias="X-AIBA-User-ID")):
        authorize(authorization)
        principal = user_from_header(x_aiba_user_id)
        conversation_id = body.conversation_id
        if conversation_id and not _CONVERSATION_RE.fullmatch(conversation_id):
            raise HTTPException(400, "Invalid conversation_id")
        with agent.approvals.request_scope(body.approved_tools, principal=principal, store=approval_store, ttl_seconds=300):
            outcome_handler = getattr(agent, "handle_result", None)
            result = (outcome_handler or agent.handle)(
                body.instruction,
                propose_skill=False,
                task_type=body.task_type,
                manual_model_id=body.model_id,
                user_id=principal,
                onboard=False,
                conversation_id=conversation_id,
            )
            pending = agent.approvals.pending_requests()
            for item in pending:
                item["approval_token"] = approval_store.issue(principal, item["fingerprint"])
                item["expires_in_seconds"] = 300
        outcome = result if outcome_handler else {"status": "complete", "result": result}
        return {
            "status": "approval_required" if pending else outcome["status"],
            "result": outcome["result"],
            "task_id": outcome.get("task_id"),
            "approval_required": pending,
            "input_mode": body.input_mode,
            "user_scope": principal,
            "conversation_id": conversation_id,
        }

    class WorkforceActionIn(BaseModel):
        model_config = {'extra':'forbid'}
        workspace: str = Field(min_length=1,max_length=128)
        action: str = Field(min_length=1,max_length=32)
        payload: dict = Field(default_factory=dict)
        approved_tools: list[str] = Field(default_factory=list,max_length=50)

    @app.post('/v1/product/workforce')
    def workforce_action(body: WorkforceActionIn,
                         authorization: str | None = Header(default=None),
                         x_aiba_user_id: str | None = Header(default=None,alias='X-AIBA-User-ID')):
        authorize(authorization)
        principal=user_from_header(x_aiba_user_id)
        from supervision.actions import WorkforceActions
        def call_mcp(server,tool,args):
            context=getattr(agent,'_user_context',None)
            token=context.set(principal) if context is not None else None
            try:
                blocked=agent.personal.blocked_tools(principal) if hasattr(agent,'personal') else set()
                return agent.registry.execute('mcp_call',{'server_id':server,'tool':tool,'arguments':args},blocked=blocked)
            finally:
                if context is not None and token is not None:context.reset(token)
        actions=WorkforceActions(Path(agent.settings.data_dir)/'workforce.db',lambda:principal,agent.approvals,
            notify=(lambda owner,workspace:agent.events.publish('workforce_changed',owner=owner,workspace=workspace)) if hasattr(agent,'events') else None,
            call_mcp=call_mcp if hasattr(agent,'registry') else None)
        with agent.approvals.request_scope(body.approved_tools,principal=principal,store=approval_store,ttl_seconds=300):
            result=actions.act(body.workspace,body.action,body.payload)
            pending=agent.approvals.pending_requests()
            for item in pending:
                item['approval_token']=approval_store.issue(principal,item['fingerprint'])
                item['expires_in_seconds']=300
        return {'status':'approval_required' if pending else ('complete' if result.ok else 'blocked'),
                'result':result.output,'error':result.error,'approval_required':pending,'user_scope':principal}

    class DeviceActionIn(BaseModel):
        model_config = {'extra':'forbid'}
        workspace: str = Field(min_length=1,max_length=128)
        device_id: str | None = Field(default=None,max_length=128)
        action: str = Field(default='report',min_length=1,max_length=32)
        requirements: dict | None = None
        arguments: dict = Field(default_factory=dict)
        operation_id: str | None = Field(default=None,max_length=128)
        approved_tools: list[str] = Field(default_factory=list,max_length=50)

    @app.post('/v1/product/devices')
    def device_action(body: DeviceActionIn,
                      authorization: str | None = Header(default=None),
                      x_aiba_user_id: str | None = Header(default=None,alias='X-AIBA-User-ID')):
        authorize(authorization)
        principal=user_from_header(x_aiba_user_id)
        from computer.devices import DeviceActions
        from agent.tasks import TaskStore
        tool='device_report' if body.action=='report' else 'device_action'
        if hasattr(agent,'registry'):
            blocked=agent.personal.blocked_tools(principal) if hasattr(agent,'personal') else set()
            if agent.registry.blocked(tool,extra=blocked):raise HTTPException(403,'Device operation disabled')
        tasks=getattr(agent,'tasks',None) or TaskStore(Path(agent.settings.data_dir)/'tasks.db')
        devices=DeviceActions(Path(agent.settings.data_dir)/'node-devices.json',lambda:principal,agent.approvals,tasks,
            permitted=lambda:not hasattr(agent,'registry') or not agent.registry.blocked('device_action',extra=agent.personal.blocked_tools(principal) if hasattr(agent,'personal') else set()))
        with agent.approvals.request_scope(body.approved_tools,principal=principal,store=approval_store,ttl_seconds=300):
            result=(devices.report(body.workspace) if body.action=='report' else
                    devices.act(body.workspace,body.device_id,body.action,body.arguments,body.operation_id,body.requirements))
            pending=agent.approvals.pending_requests()
            for item in pending:
                item['approval_token']=approval_store.issue(principal,item['fingerprint'])
                item['expires_in_seconds']=300
        status='complete' if result.ok and result.verified is True else ('partial' if result.dispatched else 'blocked')
        return {'status':'approval_required' if pending else status,'outcome':result.outcome,'evidence':result.evidence,
                'result':result.output,'error':result.error,'approval_required':pending,'user_scope':principal}

    return app
