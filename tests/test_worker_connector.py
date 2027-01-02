"""Run the real worker transports across local sockets using disposable credentials."""
import asyncio
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from fastapi import FastAPI
import uvicorn
from api.inbox import install_inbox
from api.worker_connector import deliver, transport
from supervision.http_adapter import HTTPAgentAdapter
from supervision.inbox import Inbox, issue
from supervision.store import WorkforceStore


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'workforce.db'
        store=WorkforceStore(path)
        self.board=Inbox(path)
        def add():
            aid=store.register('owner','studio','Test','writer','inbox',['submit'])
            return aid,issue(path,'owner','studio',aid,messaging=True)
        self.first,self.token=add()
        self.second,self.other=add()
        app=FastAPI()
        install_inbox(app,SimpleNamespace(
            settings=SimpleNamespace(data_dir=path.parent,supervision_enabled=True),
            personal=SimpleNamespace(blocked_tools=lambda owner: []),
            registry=SimpleNamespace(blocked=lambda *_:False)))
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        self.addCleanup(sock.close)
        self.url='http://127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(app,log_level='error',lifespan='off',ws='none',
                                             timeout_graceful_shutdown=1))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        self.addCleanup(thread.join,4)
        self.addCleanup(setattr,server,'should_exit',True)
        deadline=time.monotonic()+5
        while not server.started and time.monotonic()<deadline:
            time.sleep(.02)
        self.assertTrue(server.started)
        self.env={'AIBA_WORKER_TOKEN':self.token,'AIBA_WORKER_URL':self.url,'AIBA_WORKER_LOOPBACK':'1'}

    def test_stream_to_signed_webhook_requires_matching_receipt(self):
        received=[]
        class Hook(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                body=self.rfile.read(int(self.headers['Content-Length']))
                received.append((self.headers,body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({'event_id':json.loads(body)['event_id']}).encode())
        hook=ThreadingHTTPServer(('127.0.0.1',0),Hook)
        self.addCleanup(hook.server_close)
        threading.Thread(target=hook.serve_forever,daemon=True).start()
        self.addCleanup(hook.shutdown)
        target=HTTPAgentAdapter('http://127.0.0.1:'+str(hook.server_port)+'/wake','AIBA_HOOK_TOKEN',True)
        event=self.board.send(self.other,self.first,'private text',uuid.uuid4().hex)
        key=secrets.token_hex(32)
        def send(_,msg):
            deliver(target,msg)
            return False
        with patch.dict(os.environ,{**self.env,'AIBA_HOOK_TOKEN':secrets.token_hex(32),'AIBA_HOOK_SIGNING_KEY':key}):
            transport()._request('GET','/v1/worker/stream',time.monotonic()+5,event_callback=send)
        headers,body=received[0]
        self.assertNotIn(b'private text',body)
        self.assertNotIn(self.token,str(headers))
        self.assertEqual(json.loads(body)['event_id'],event)
        signature=hmac.new(key.encode(),headers['X-AIBA-Timestamp'].encode()+b'.'+body,hashlib.sha256).hexdigest()
        self.assertEqual(headers['X-AIBA-Signature'],'v1='+signature)
        self.assertEqual(self.board.events(self.token)[0]['event_id'],event)

    @unittest.skipUnless(importlib.util.find_spec('mcp'),'Optional MCP SDK')
    def test_independent_stdio_client(self):
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters,stdio_client
        async def run():
            server=StdioServerParameters(command=sys.executable,args=['-m','api.worker_connector','mcp'],env=self.env)
            async with stdio_client(server) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    listing=await session.list_tools()
                    self.assertIn('claim_assignment',{t.name for t in listing.tools})
                    reply=await session.call_tool('send_message',{'recipient':self.second,
                        'request_id':uuid.uuid4().hex,'text':'MCP handoff'})
                    self.assertIs(getattr(reply,'is_error',getattr(reply,'isError',None)),False)
        asyncio.run(asyncio.wait_for(run(),30))
        self.assertEqual(self.board.events(self.other)[0]['payload']['text'],'MCP handoff')
