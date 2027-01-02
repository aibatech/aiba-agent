"""Worker-only API. Never accept owner, sender, permissions or approval from a client."""
import asyncio
import json
import time
from pathlib import Path

from fastapi import Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from supervision.inbox import Inbox


class Claim(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    claim_id: str = Field(pattern='^[0-9a-f]{32}$')


class Deliver(Claim):
    artifact_base64: str = Field(min_length=4,max_length=1398104)


class Message(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    recipient: str = Field(pattern='^[0-9a-f]{32}$')
    request_id: str = Field(pattern='^[0-9a-f]{32}$')
    text: str = Field(min_length=1,max_length=4096)


def install_inbox(app, agent):
    path = Path(agent.settings.data_dir)/'workforce.db'
    prefix = '/v1/worker'
    board = None

    def call(authorization, method, *args):
        nonlocal board
        if not authorization or not authorization.startswith('Bearer aibaw_'):
            raise HTTPException(401,'Worker credential required')
        if not agent.settings.supervision_enabled or agent.registry.blocked('workforce_manage'):
            raise HTTPException(403,'Workforce management disabled')
        if board is None:
            board = Inbox(path, lambda owner: not agent.registry.blocked(
                'workforce_manage', agent.personal.blocked_tools(owner)))
        try:
            return getattr(board,method)(authorization[7:], *args)
        except PermissionError:
            raise HTTPException(403,'Worker access denied') from None
        except KeyError:
            raise HTTPException(404,'Event unavailable') from None
        except ValueError:
            raise HTTPException(400,'Invalid or conflicting worker request') from None

    @app.get(prefix+'/identity')
    def identity(authorization: str | None = Header(default=None)):
        return call(authorization,'identity')

    @app.get(prefix+'/events')
    def events(authorization: str | None = Header(default=None)):
        return {'events':call(authorization,'events')}

    @app.post(prefix+'/messages')
    def send(body: Message, authorization: str | None = Header(default=None)):
        event = call(authorization,'send',body.recipient,body.text,body.request_id)
        return {'event_id':event,'status':'queued'}

    @app.post(prefix+'/messages/{event}/ack')
    def ack(event: str, authorization: str | None = Header(default=None)):
        call(authorization,'acknowledge',event)
        return {'acknowledged':True}

    @app.post(prefix+'/tasks/{event}/claim')
    def claim(event: str, body: Claim, authorization: str | None = Header(default=None)):
        return call(authorization,'task',event,body.claim_id)

    @app.post(prefix+'/tasks/{event}/result')
    def result(event: str, body: Deliver, authorization: str | None = Header(default=None)):
        return call(authorization,'task',event,body.claim_id,body.artifact_base64)

    async def stream(auth):
        cursor = 0
        heartbeat = time.monotonic()+15
        while True:
            try:
                batch = await asyncio.to_thread(call,auth,'events',cursor)
            except HTTPException:
                return
            for item in batch:
                cursor = item['seq']
                yield item
            if time.monotonic() >= heartbeat:
                yield None
                heartbeat = time.monotonic()+15
            if len(batch)<32:
                await asyncio.sleep(1)

    @app.get(prefix+'/stream')
    async def subscribe(authorization: str | None = Header(default=None)):
        await asyncio.to_thread(call,authorization,'identity')
        async def output():
            async for item in stream(authorization):
                if item is None:
                    yield ': keepalive\n\n'
                else:
                    yield f"id: {item['event_id']}\ndata: {json.dumps(item)}\n\n"
        return StreamingResponse(output(),media_type='text/event-stream',
                                 headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})

    @app.websocket(prefix+'/ws')
    async def socket(ws: WebSocket):
        auth = ws.headers.get('authorization')
        try:
            await asyncio.to_thread(call,auth,'identity')
        except HTTPException:
            await ws.close(code=4403)
            return
        await ws.accept()
        try:
            async for item in stream(auth):
                await ws.send_json(item or {'type':'heartbeat'})
            await ws.close(code=4403)
        except (WebSocketDisconnect, OSError):
            return
