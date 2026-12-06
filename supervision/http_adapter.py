"""Owner-configured AIBA Workforce Protocol v1 transport.

This is an explicit integration contract, not an invented third-party API.
Public agents require DNS-pinned verified HTTPS. Local HTTP is opt-in and
restricted to literal loopback addresses. Redirects and proxy inheritance are
never permitted; credentials are resolved by environment name at call time.
"""
from __future__ import annotations
import base64
from dataclasses import dataclass
import ipaddress
import json
import math
import os
import re
import time
from urllib.parse import urlsplit
from security.public_http import PinnedHTTP, PinnedHTTPS, resolve_target

MAX_RESPONSE=1500000

@dataclass(frozen=True)
class HTTPAgentAdapter:
    endpoint: str
    credential_env: str
    allow_loopback: bool=False

    def __post_init__(self):
        parsed=urlsplit(self.endpoint)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname or any(ord(c)<33 for c in self.endpoint):
            raise ValueError('Credential-free fixed agent base URL required')
        if not re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}',self.credential_env):
            raise ValueError('Credential environment variable name required')
        if type(self.allow_loopback) is not bool: raise ValueError('Explicit loopback policy required')
        local=self._local(parsed.hostname)
        if parsed.scheme!='https' and not (parsed.scheme=='http' and local and self.allow_loopback):
            raise ValueError('Verified HTTPS required except explicitly configured literal loopback')
        if local and not self.allow_loopback: raise ValueError('Loopback requires owner opt-in')

    @staticmethod
    def _local(host):
        try:return ipaddress.ip_address(host).is_loopback
        except ValueError:return False

    @property
    def binding(self):
        return {'protocol':'aiba-workforce-v1','endpoint':self.endpoint.rstrip('/'),
                'credential_env':self.credential_env,'allow_loopback':self.allow_loopback}

    def _request(self, method, suffix, deadline, payload=None, extra_headers=None, event_callback=None):
        token=os.environ.get(self.credential_env,'')
        if not token or len(token)>4096 or any(ord(c)<33 or ord(c)>126 for c in token):
            raise ValueError('Agent credential missing or invalid')
        url=self.endpoint.rstrip('/')+suffix; parsed=urlsplit(url)
        remaining=deadline-time.monotonic()
        if remaining<=0: raise TimeoutError('Agent operation deadline exceeded')
        if self.allow_loopback and self._local(parsed.hostname):
            host=parsed.hostname; port=parsed.port or (443 if parsed.scheme=='https' else 80); address=host
        else:
            parsed,host,port,address=resolve_target(url)
        connection=(PinnedHTTPS if parsed.scheme=='https' else PinnedHTTP)(host,port,address,remaining)
        body=None if payload is None else json.dumps(payload,allow_nan=False,separators=(',',':')).encode()
        if body is not None and len(body)>65536: raise ValueError('Assignment exceeds transport limit')
        try:
            connection.request(method,parsed.path or '/',body=body,headers={**(extra_headers or {}),
                'Authorization':'Bearer '+token,'Content-Type':'application/json',
                'Accept':'text/event-stream' if event_callback else 'application/json','Accept-Encoding':'identity'})
            response=connection.getresponse()
            if response.status not in {200,201,202}: raise RuntimeError('Agent request was not accepted')
            if response.getheader('Content-Encoding','identity')!='identity': raise ValueError('Unsupported agent response encoding')
            if event_callback and response.getheader('Content-Type','').split(';')[0]!='text/event-stream':raise ValueError('Documented SSE response required')
            length=response.getheader('Content-Length')
            if length is not None and not 0<=int(length)<=MAX_RESPONSE: raise ValueError('Agent response too large')
            chunks=[]; size=0; pending=b''; event='message'; data=[]
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0: raise TimeoutError('Agent response deadline exceeded')
                if connection.sock is not None: connection.sock.settimeout(remaining)
                chunk=response.read1(min(65536,MAX_RESPONSE-size+1))
                if not chunk: break
                size+=len(chunk)
                if size>MAX_RESPONSE: raise ValueError('Agent response too large')
                if event_callback:
                    pending+=chunk
                    if len(pending)>65536:raise ValueError('Event line exceeds limit')
                    while b'\n' in pending:
                        line,pending=pending.split(b'\n',1);line=line.rstrip(b'\r')
                        if not line:
                            if data:
                                item=json.loads(b'\n'.join(data))
                                if not isinstance(item,dict):raise ValueError('Structured event required')
                                if event_callback(event,item) is False:return {'stream':'closed'}
                            event='message';data=[]
                        elif line.startswith(b'event:'):event=line[6:].strip().decode()
                        elif line.startswith(b'data:'):data.append(line[5:].lstrip())
                        # Comments/keepalives, event IDs and vendor text are never executed.
                else:chunks.append(chunk)
            if event_callback:return {'stream':'ended'}
            if length is not None and int(length)!=size: raise ValueError('Truncated agent response')
            result=json.loads(b''.join(chunks))
            if not isinstance(result,dict): raise ValueError('Agent response must be an object')
            return result
        finally:connection.close()

    def capabilities(self, timeout_seconds=10):
        if not math.isfinite(timeout_seconds) or not 0<timeout_seconds<=300: raise ValueError('Bounded timeout required')
        result=self._request('GET','/capabilities',time.monotonic()+timeout_seconds)
        capabilities=result.get('capabilities')
        if result.get('protocol')!='aiba-workforce-v1' or not isinstance(capabilities,list) or any(c not in {'submit','status','result','cancel'} for c in capabilities):
            raise ValueError('Unsupported agent protocol or capability declaration')
        return frozenset(capabilities)

    def check_health(self, *, timeout_seconds=10):
        self.capabilities(timeout_seconds)
        return True  # Authenticated protocol connectivity, not workload or task success.

    def status(self, attempt, timeout_seconds=10):
        if not re.fullmatch(r'[a-f0-9]{32}',attempt): raise ValueError('Exact attempt ID required')
        if not math.isfinite(timeout_seconds) or not 0<timeout_seconds<=300: raise ValueError('Bounded timeout required')
        return self._request('GET','/assignments/'+attempt,time.monotonic()+timeout_seconds)

    def cancel(self, attempt, timeout_seconds=10):
        if not re.fullmatch(r'[a-f0-9]{32}',attempt): raise ValueError('Exact attempt ID required')
        if 'cancel' not in self.capabilities(timeout_seconds):
            raise NotImplementedError('Remote cancellation is unsupported')
        return self._request('POST','/assignments/'+attempt+'/cancel',time.monotonic()+timeout_seconds,{'id':attempt})

    def submit(self, assignment, *, idempotency_key, timeout_seconds):
        return self._submit(assignment,idempotency_key,timeout_seconds,None)

    def submit_managed(self, assignment, *, idempotency_key, timeout_seconds, on_progress, on_remote_id):
        return self._submit(assignment,idempotency_key,timeout_seconds,on_progress)

    def _submit(self, assignment, idempotency_key, timeout_seconds, on_progress):
        if not re.fullmatch(r'[a-f0-9]{32}',idempotency_key): raise ValueError('Exact attempt ID required')
        if not math.isfinite(timeout_seconds) or not 0<timeout_seconds<=300: raise ValueError('Bounded timeout required')
        deadline=time.monotonic()+timeout_seconds
        if not {'submit','status','result'}<=self.capabilities(timeout_seconds):
            raise ValueError('Agent does not support assignment execution and results')
        # Never send approvals, credential names/values or the verifier's expected output.
        request={key:assignment[key] for key in ('owner','workspace','assignment_id','agent_id','description','criteria','dependencies','max_cost_cents')}
        request['dependency_inputs']=assignment.get('dependency_inputs',[])
        request['id']=idempotency_key
        result=self._request('POST','/assignments',deadline,request)
        while True:
            if result.get('id')!=idempotency_key: raise ValueError('Agent returned a different assignment identity')
            state=result.get('state')
            if state=='completed':
                encoded=result.get('artifact_base64')
                if not isinstance(encoded,str): raise ValueError('Completed report lacks artifact evidence')
                artifact=base64.b64decode(encoded,validate=True)
                if len(artifact)>1024*1024: raise ValueError('Artifact exceeds limit')
                return artifact
            if state in {'failed','cancelled'}:
                from supervision.adapters import AgentTerminalError
                raise AgentTerminalError(state)
            if state not in {'acknowledged','in_progress'}: raise RuntimeError('Agent failed, cancelled or returned unsupported state')
            if on_progress is not None:on_progress({'id':idempotency_key,'state':state})
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError('Agent execution deadline exceeded; inspect remote status before retrying')
            time.sleep(min(.1,remaining))
            result=self._request('GET','/assignments/'+idempotency_key,deadline)
