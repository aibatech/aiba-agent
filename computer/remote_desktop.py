"""AIBA-facing adapter for the operator-configured read-only companion."""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import uuid
from urllib.parse import urlsplit

from computer.companion import private_bind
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
        self._browser_enabled=os.getenv('AIBA_REMOTE_NODE_BROWSER_ENABLED','').strip().lower() in ('1','true','yes','on')
        profile=os.getenv('AIBA_REMOTE_NODE_PROFILE','').strip()
        self._uses_profile=bool(profile)
        if profile:
            # A supplied profile is authoritative. Never silently use stale environment credentials.
            self.url=self.token_file=self.fingerprint=self.ca_file=''
            try:
                self._configure_profile(Path(profile))
            except (OSError,ValueError,RecursionError):
                pass

    @staticmethod
    def _read_owner_profile_file(path: Path) -> str:
        with binary_reader(path) as stream:
            if os.name=='posix':
                info=os.fstat(stream.fileno())
                if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
                    raise ValueError('Profile and token files must be owner-only')
            data=stream.read(8193)
        if len(data)>8192:
            raise ValueError('Companion profile or token exceeds size limit')
        return data.decode('utf-8')

    def _configure_profile(self, path: Path) -> None:
        if not path.is_absolute() or path.resolve().is_relative_to(self.resolve('.')):
            raise ValueError('Use an absolute owner-private profile outside the AIBA workspace')
        doc=json.loads(self._read_owner_profile_file(path))
        if not isinstance(doc,dict) or set(doc)!={'version','url','cert_sha256'} or type(doc['version']) is not int or doc['version']!=1:
            raise ValueError('Invalid companion profile')
        url,pin=doc['url'],doc['cert_sha256']
        if not isinstance(url,str) or not isinstance(pin,str) or not re.fullmatch(r'[0-9a-f]{64}',pin):
            raise ValueError('Invalid companion address or certificate pin')
        target=urlsplit(url)
        if not target.hostname or not private_bind(target.hostname) or not target.port or url!=f'https://{target.hostname}:{target.port}':
            raise ValueError('Expected an exact private HTTPS IPv4 origin and port')
        # Fixed names are intentionally not configurable by profile contents.
        self.url,self.fingerprint=url,pin
        self.token_file=str(path.parent/'token')
        self.ca_file=str(path.parent/'cert.pem')

    @property
    def browser_configured(self) -> bool:
        return self.configured and self._browser_enabled

    @property
    def configured(self) -> bool:
        return bool(self.url and self.token_file and self.fingerprint)

    def call(self, action: str, args: dict) -> ToolResult:
        if not self.configured:
            return ToolResult(False,error='A private companion URL, token file and TLS fingerprint are required.')
        if action in {'browser_verify','browser_read'} and not self.browser_configured:
            return ToolResult(False,error='The owner must enable remote browser checks on the AIBA host.')
        try:
            path=Path(self.token_file)
            if not path.is_absolute() or path.resolve().is_relative_to(self.resolve('.')):
                raise ValueError('Use an absolute private token path outside the agent workspace')
            token=(self._read_owner_profile_file(path) if self._uses_profile else read_private_text(path)).strip()
            if not re.fullmatch(r'[A-Za-z0-9_-]{32,256}',token):
                raise ValueError('Invalid pairing token file')
            ca=Path(self.ca_file) if self.ca_file else None
            if ca and (not ca.is_absolute() or ca.resolve().is_relative_to(self.resolve('.'))):
                raise ValueError('Use an absolute trust path outside the agent workspace')
            response=RemoteNodeTransport(self.url,token,self.fingerprint,ca_file=str(ca) if ca else None,
                                         timeout_s=35 if action in {'browser_verify','browser_read'} else 10).call(action,args)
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

    def browser_verify(self) -> ToolResult:
        result=self.call('browser_verify',{})
        if not result.ok:
            return result
        evidence=result.output
        if isinstance(evidence,dict) and evidence.get('url')=='https://example.com/' and evidence.get(
                'status')=='verified' and all(evidence.get(key) is True for key in (
                    'startup_verified','navigation_verified','content_verified')):
            return ToolResult(True,evidence,verified=True,evidence={'source':'paired_companion','scope':'fixed_public_browser'})
        # A valid node can return partial evidence. Do not report verified just because the RPC succeeded.
        return ToolResult(False,evidence,error='The paired companion could not verify the full browser check.',verified=False)

    def browser_read(self,url: str) -> ToolResult:
        result=self.call('browser_read',{'url':url})
        if not result.ok:
            return result
        row=result.output
        if (row.get('requested_url')==url and row.get('readback_verified') is True
                and type(row.get('url')) is str and type(row.get('title')) is str
                and type(row.get('text')) is str and 0<len(row['text'])<=12000):
            return ToolResult(True,row,verified=True,evidence={'source':'paired_companion','scope':'public_page_readback'})
        return ToolResult(False,error='The paired companion did not verify a public HTML read.')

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
            Tool('desktop_remote_browser_verify','Run the approved isolated fixed public browser check on the paired computer; no existing tabs, login, or user-chosen URL.',
                 self.browser_verify,schema()),
            Tool('desktop_remote_browser_read','Read public HTML from an owner-allowlisted HTTPS origin on the paired computer. No query strings, login, scripts or page mutations.',
                 self.browser_read,schema({'url':{'type':'string'}},['url'])),
            Tool('desktop_remote_screen_size','Read the approved companion screen dimensions after owner approval.',
                 lambda:self.call('screen_size',{}),schema()),
            Tool('desktop_remote_screenshot','Capture the approved companion display into an AIBA workspace PNG after owner approval.',
                 self.screenshot,schema(path_input)),
            Tool('desktop_remote_list_files','List eligible entries in the owner-designated companion folder after owner approval.',
                 lambda path='.':self.call('list_files',{'path':path}),schema(path_input)),
            Tool('desktop_remote_read_file','Read an approved text file from the owner-designated companion folder after owner approval.',
                 lambda path:self.call('read_file',{'path':path}),schema(path_input,['path'])),
        ]
