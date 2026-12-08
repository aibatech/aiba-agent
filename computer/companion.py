"""Read-only AIBA desktop companion on a private interface."""
from __future__ import annotations

import argparse
import base64
import io
import ipaddress
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import secrets
import ssl
import stat
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from computer.remote_transport import ACTION_PATH, MAX_REPLY_BYTES, MAX_REQUEST_BYTES, RemoteNodeRequestVerifier
from security.private_file import read_private_text, write_private_text
from tools.host_files import _DESCRIPTOR_PATHS, _parent_descriptor
from tools.windows_paths import pinned_parent
from tools.workspace_io import binary_reader

FILE_LIMIT = 128*1024
PNG_LIMIT = 5*1024*1024
MAX_SHARED_ENTRIES = 100
_PRIVATE_NETWORKS = tuple(ipaddress.ip_network(value) for value in
                          ('127.0.0.0/8','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10'))
_TEXT_SUFFIXES = {'.txt','.md','.json','.csv','.tsv'}
_BLOCKED_PARTS = {'credentials','secrets','private','tokens','passwords','keychains','desktop.ini'}


def _safe_part(part: str) -> bool:
    return bool(part and len(part)<=128 and not part.startswith('.') and part.casefold() not in _BLOCKED_PARTS
                and all(c not in part for c in '\\:\x00') and not any(ord(c)<32 for c in part)
                and not part.endswith((' ','.')))


class SharedFolder:
    def __init__(self, root: Path):
        self.root = root.absolute()
        resolved = self.root.resolve(strict=True)
        if not self.root.is_dir() or resolved in {Path(resolved.anchor),Path.home().resolve()}:
            raise ValueError('Choose a dedicated existing shared folder, not a drive or home directory')
        # Pinning below rejects links on access. Do not normalize them away for reads.
        # Resolve only the trusted path the operator supplied at startup (e.g. /var on macOS).
        self.root = resolved

    def path(self, relative: str, *, allow_root: bool = False) -> Path:
        if allow_root and relative == '.':
            return self.root
        if not isinstance(relative,str) or not 0<len(relative)<=512:
            raise ValueError('A relative shared-folder path is required')
        parts=relative.split('/')
        if not all(_safe_part(part) for part in parts):
            raise ValueError('Invalid shared-folder path')
        return self.root.joinpath(*parts)

    def list(self, relative: str = '.') -> dict:
        path = self.path(relative, allow_root=True)
        rows=[]
        scan_truncated=False
        marker=path/'.aiba-companion-listing'
        guard=_parent_descriptor(marker) if _DESCRIPTOR_PATHS else pinned_parent(marker)
        with guard as fd, os.scandir(fd if fd is not None else path) as entries:
            for index,entry in enumerate(entries):
                if index>=500 or len(rows)>=MAX_SHARED_ENTRIES:
                    scan_truncated=True
                    break
                if not _safe_part(entry.name):
                    continue
                meta=entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(meta.st_mode) or getattr(meta,'st_file_attributes',0)&0x400:
                    continue
                directory=stat.S_ISDIR(meta.st_mode)
                if directory or (stat.S_ISREG(meta.st_mode) and Path(entry.name).suffix.casefold() in _TEXT_SUFFIXES):
                    rows.append({'name':entry.name,'type':'directory' if directory else 'file'})
        return {'entries':sorted(rows,key=lambda row:row['name']),'truncated':scan_truncated}

    def read(self, relative: str) -> dict:
        path = self.path(relative)
        if path.suffix.casefold() not in _TEXT_SUFFIXES:
            raise PermissionError('Only approved text file types can be read')
        with binary_reader(path) as value:
            raw=value.read(FILE_LIMIT+1)
        if len(raw)>FILE_LIMIT or b'\x00' in raw:
            raise ValueError('Unsupported or oversized shared text file')
        return {'path':relative,'text':raw.decode('utf-8')}


class Screen:
    def size(self) -> dict:
        from computer.controller import _PyAutoGuiBackend
        width,height=_PyAutoGuiBackend().size
        return {'width':width,'height':height}

    def screenshot(self) -> dict:
        from PIL import ImageGrab
        image=ImageGrab.grab()
        try:
            image.thumbnail((1920,1920))
            data=io.BytesIO()
            image.save(data,format='PNG')
            raw=data.getvalue()
        finally:
            image.close()
        if not raw or len(raw)>PNG_LIMIT:
            raise ValueError('Screen image exceeds its limit')
        return {'png':base64.b64encode(raw).decode('ascii')}


class Companion:
    def __init__(self, token: str, *, screen: Screen | None = None, share: SharedFolder | None = None, budget: int = 500, allow_browser: bool = False,
                 browser_origins: list[str] | None = None):
        if screen is None and share is None and not allow_browser:
            raise ValueError('Select screen access, a shared folder, or the fixed browser check')
        self.verifier=RemoteNodeRequestVerifier(token)
        self.screen,self.share=screen,share
        self.allow_browser=allow_browser
        if browser_origins and not allow_browser:
            raise ValueError('Browser origins require separate browser opt-in')
        if browser_origins:
            from computer.companion_browser import CompanionBrowser
            self.browser_reader=CompanionBrowser(browser_origins)
        else:
            self.browser_reader=None
        self.limit=max(1,min(int(budget),5000))
        self.used=0

    def dispatch(self, payload) -> dict:
        if not isinstance(payload,dict) or set(payload)!={'action','arguments'} or not isinstance(payload['arguments'],dict):
            return {'ok':False,'error':'Invalid companion request'}
        action,args=payload['action'],payload['arguments']
        if action=='status' and not args:
            return {'ok':True,'result':{'online':True,'capabilities':(['screen_size','screenshot'] if self.screen else [])
                                       +(['list_files','read_file'] if self.share else [])
                                       +(['browser_verify'] if self.allow_browser else [])
                                       +(['browser_read'] if self.browser_reader is not None else []),'budget':
                                           {'limit':self.limit,'used':self.used,'remaining':self.limit-self.used}}}
        operation=None
        if self.screen and action=='screen_size' and not args:
            operation=self.screen.size
        elif self.screen and action=='screenshot' and not args:
            operation=self.screen.screenshot
        elif self.share and action=='list_files' and set(args)<={'path'}:
            relative=args.get('path','.')
            operation=lambda:self.share.list(relative)
        elif self.share and action=='read_file' and set(args)=={'path'}:
            relative=args['path']
            operation=lambda:self.share.read(relative)
        elif self.allow_browser and action=='browser_verify' and not args:
            from diagnostics.browser_readiness import verify_public_browser
            operation=verify_public_browser
        elif self.browser_reader is not None and action=='browser_read' and set(args)=={'url'}:
            reader=self.browser_reader
            operation=lambda:reader.read(args['url'])
        if operation is None:
            return {'ok':False,'error':'This action is not enabled on the companion'}
        if self.used>=self.limit:
            return {'ok':False,'error':'Companion action budget exhausted; check the desktop'}
        self.used+=1
        try:
            return {'ok':True,'result':operation()}
        except (OSError,ValueError,RuntimeError,ImportError):
            return {'ok':False,'error':'Companion could not complete the read. Check permissions, display or shared-file access locally.'}


def private_bind(host: str) -> bool:
    try:
        address=ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in _PRIVATE_NETWORKS)


class CompanionServer(HTTPServer):
    def __init__(self, address, app: Companion, ctx: ssl.SSLContext):
        if not private_bind(address[0]):
            raise ValueError('Bind to an exact loopback, private LAN or Tailscale IPv4 address')
        self.app,self.ctx=app,ctx
        super().__init__(address,CompanionHandler)

    def get_request(self):
        client, address=super().get_request()
        client.settimeout(6)
        try:
            return self.ctx.wrap_socket(client,server_side=True),address
        except OSError:
            client.close()
            raise

    def handle_error(self, request, client_address):
        # Never print request bodies, credential headers, paths or client data.
        pass


class CompanionHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, status: int, data: dict):
        body=json.dumps(data,separators=(',',':')).encode()
        if len(body)>MAX_REPLY_BYTES:
            status,body=413,b'{"ok":false}'
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path!=ACTION_PATH:
            self.send_json(404,{'ok':False})
            return
        try:
            lengths=self.headers.get_all('Content-Length',[])
            size=int(lengths[0]) if len(lengths)==1 else 0
        except ValueError:
            size=0
        if not 0<size<=MAX_REQUEST_BYTES or self.headers.get('Transfer-Encoding'):
            self.send_json(400,{'ok':False})
            return
        body=self.rfile.read(size)
        if len(body)!=size or not self.server.app.verifier.verify(
                'POST',ACTION_PATH,body,self.headers.get('X-AIBA-Timestamp',''),
                self.headers.get('X-AIBA-Nonce',''),self.headers.get('X-AIBA-Signature','')):
            self.send_json(401,{'ok':False})
            return
        try:
            payload=json.loads(body)
        except (ValueError,RecursionError):
            self.send_json(400,{'ok':False})
            return
        self.send_json(200,self.server.app.dispatch(payload))


def initialize_pairing(directory: Path,address: str,port: int = 8766) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    if not private_bind(address):
        raise ValueError('A private IPv4 address is required for pairing')
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError('A port from 1 through 65535 is required')
    directory=directory.expanduser().absolute()
    directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'AIBA Private Desktop Companion')])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5))
          .not_valid_after(now+timedelta(days=90))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]),critical=False)
          .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
          .sign(key,hashes.SHA256()))
    write_private_text(directory/'token',secrets.token_urlsafe(48)+'\n')
    write_private_text(directory/'key.pem',key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode('ascii'))
    write_private_text(directory/'cert.pem',cert.public_bytes(serialization.Encoding.PEM).decode('ascii'))
    pin=cert.fingerprint(hashes.SHA256()).hex()
    write_private_text(directory/'fingerprint.txt',pin+'\n')
    write_private_text(directory/'connection.json',json.dumps({
        'version':1,'url':f'https://{address}:{port}','cert_sha256':pin,
    },indent=2)+'\n')


def main(argv: list[str] | None = None) -> int:
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    init=commands.add_parser('init',help='generate private pairing files and a pinned TLS certificate')
    init.add_argument('--config-dir',type=Path,required=True)
    init.add_argument('--address',default='127.0.0.1',help='exact private IPv4 address used by the AIBA host')
    init.add_argument('--port',type=int,default=8766,help='port recorded in the pairing profile; match serve')
    serve=commands.add_parser('serve',help='serve on a private interface until stopped')
    for name in ('token-file','cert','key'):
        serve.add_argument('--'+name,type=Path,required=True)
    serve.add_argument('--bind',default='127.0.0.1')
    serve.add_argument('--port',type=int,default=8766)
    serve.add_argument('--allow-browser',action='store_true',help='permit the isolated fixed public browser check')
    serve.add_argument('--browser-origin',action='append',help='permit read-only public HTML on this exact HTTPS origin (up to five)')
    serve.add_argument('--allow-screen',action='store_true')
    serve.add_argument('--share',type=Path)
    serve.add_argument('--budget',type=int,default=500)
    a=p.parse_args(argv)
    try:
        if a.command=='init':
            initialize_pairing(a.config_dir,a.address,a.port)
            print('Private companion pairing files created. Transfer only connection.json, cert.pem, and token securely to the AIBA owner; never copy the TLS private key.')
            return 0
        token=read_private_text(a.token_file).strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{32,256}',token):
            raise ValueError('Invalid node pairing token file')
        share=SharedFolder(a.share) if a.share else None
        if share and any(path.resolve().is_relative_to(share.root) for path in (a.token_file,a.key)):
            raise ValueError('The pairing token and TLS key must be outside the shared folder')
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(a.cert,a.key)
        companion=Companion(token, screen=Screen() if a.allow_screen else None, share=share, budget=a.budget, allow_browser=a.allow_browser, browser_origins=a.browser_origin)
        with CompanionServer((a.bind,a.port),companion,ctx) as server:
            print('AIBA companion is listening on its configured private interface. Stop it with Ctrl+C.',flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError,ValueError):
        print('Companion setup failed. Check the private bind, dedicated share, TLS files, and pairing token. An existing token was not replaced.',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
