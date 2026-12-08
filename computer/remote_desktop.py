"""AIBA-facing adapter for the operator-configured read-only companion."""
from __future__ import annotations

import base64
import hashlib
import http.client
import os
from pathlib import Path
import re
import uuid

from computer.remote_transport import RemoteNodeTransport
from security.private_file import read_private_text
from tools.base import Tool, ToolResult
from tools.workspace_io import atomic_write, binary_reader

_REMOTE_PNG_LIMIT=5*1024*1024
_PNG_SIGNATURE=b'\x89PNG\r\n\x1a\n'



class RemoteDesktop:
    def __init__(self, resolve):
        self.resolve=resolve
        self.url=os.getenv('AIBA_REMOTE_NODE_URL','').strip()
        self.token_file=os.getenv('AIBA_REMOTE_NODE_TOKEN_FILE','').strip()
        self.fingerprint=os.getenv('AIBA_REMOTE_NODE_CERT_SHA256','').strip()
        self.ca_file=os.getenv('AIBA_REMOTE_NODE_CA_FILE','').strip()

    @property
    def configured(self) -> bool:
        return bool(self.url and self.token_file and self.fingerprint)

    def call(self, action: str, args: dict) -> ToolResult:
        if not self.configured:
            return ToolResult(False,error='A private companion URL, token file and TLS fingerprint are required.')
        try:
            path=Path(self.token_file)
            if not path.is_absolute() or path.resolve().is_relative_to(self.resolve('.')):
                raise ValueError('Use an absolute private token path outside the agent workspace')
            token=read_private_text(path).strip()
            if not re.fullmatch(r'[A-Za-z0-9_-]{32,256}',token):
                raise ValueError('Invalid pairing token file')
            ca=Path(self.ca_file) if self.ca_file else None
            if ca and (not ca.is_absolute() or ca.resolve().is_relative_to(self.resolve('.'))):
                raise ValueError('Use an absolute trust path outside the agent workspace')
            response=RemoteNodeTransport(self.url,token,self.fingerprint,ca_file=str(ca) if ca else None).call(action,args)
        except (OSError,ValueError,http.client.HTTPException,RecursionError):
            return ToolResult(False,error='Companion unavailable or not authenticated. Verify its private address, certificate and token locally.')
        if response.get('ok') is not True or not isinstance(response.get('result'),dict):
            return ToolResult(False,error='Companion denied the action or could not complete the read. Check its permissions and budget.')
        return ToolResult(True,response['result'])

    def status(self) -> ToolResult:
        state=self.call('status',{})
        if not state.ok:
            return ToolResult(True,{'configured':self.configured,'online':False,'detail':state.error})
        return ToolResult(True,{'configured':True,**state.output})

    def screenshot(self, path: str = '') -> ToolResult:
        try:
            saved=self.resolve(path or 'remote-desktop/'+uuid.uuid4().hex+'.png')
            if saved.suffix.casefold()!='.png':
                raise ValueError()
        except (OSError,ValueError,PermissionError):
            return ToolResult(False,error='Choose a PNG path inside the AIBA workspace.')
        result=self.call('screenshot',{})
        if not result.ok:
            return result
        try:
            encoded=result.output['png']
            if not isinstance(encoded,str) or len(encoded)>((_REMOTE_PNG_LIMIT+2)//3)*4:
                raise ValueError()
            raw=base64.b64decode(encoded,validate=True)
            if not raw.startswith(_PNG_SIGNATURE) or len(raw)>_REMOTE_PNG_LIMIT:
                raise ValueError()
            expected=hashlib.sha256(raw).hexdigest()
            atomic_write(saved,lambda output:output.write(raw))
            with binary_reader(saved) as stream:
                observed=hashlib.sha256(stream.read(_REMOTE_PNG_LIMIT+1)).hexdigest()
            if observed!=expected:
                return ToolResult(False,error='Could not verify the saved remote screenshot.',verified=False)
            return ToolResult(True,{'path':str(saved),'bytes':len(raw)},verified=True,
                              evidence={'source':'workspace_readback','scope':'saved_screenshot_bytes'})
        except (KeyError,TypeError,OSError,ValueError):
            return ToolResult(False,error='Companion screenshot could not be saved or verified.')

    def tools(self) -> list[Tool]:
        def schema(properties=None, required=None):
            return {'type':'object','properties':properties or {},'required':required or [],'additionalProperties':False}
        path_input={'path':{'type':'string'}}
        return [
            Tool('desktop_remote_status','Check the configured remote desktop companion connection without accessing its screen or files.',self.status,schema()),
            Tool('desktop_remote_screen_size','Read the approved companion screen dimensions after owner approval.',
                 lambda:self.call('screen_size',{}),schema()),
            Tool('desktop_remote_screenshot','Capture the approved companion display into an AIBA workspace PNG after owner approval.',
                 self.screenshot,schema(path_input)),
            Tool('desktop_remote_list_files','List eligible entries in the owner-designated companion folder after owner approval.',
                 lambda path='.':self.call('list_files',{'path':path}),schema(path_input)),
            Tool('desktop_remote_read_file','Read an approved text file from the owner-designated companion folder after owner approval.',
                 lambda path:self.call('read_file',{'path':path}),schema(path_input,['path'])),
        ]
