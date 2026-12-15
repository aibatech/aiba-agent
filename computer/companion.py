"""Standalone owner-provisioned Node; no model, AgentLoop or Nexus dependency.

The listener's authority is explicitly provisioned on the device. Local execution
uses its OS account: a workspace is not an OS sandbox. Never run this as admin or
under an account able to modify the Agent's source, policy, or credential stores.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import re
import ssl
import time
import uuid
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock, BoundedSemaphore
from typing import Callable

from computer.resource_inventory import placement_resources, fits, validate_requirements
from computer.effect_ledger import EffectLedger
from computer.remote_transport import RemoteNodeRequestVerifier
from operations.maintenance import ProfileLease,MaintenanceBusy
from security.private_file import read_private_text, write_private_text
from security.policy import SecurityPolicy
from tools.base import ToolResult
from tools.host_files import HostFiles
from tools.sandbox import Sandbox

MAX_BODY=256*1024
ACTIONS={'status','operation_status','stop','revoke','host_read','host_write','host_delete','terminal','screenshot',
         'click','move','drag','scroll','press','hotkey','type_text','open_url',
         'clipboard_read','clipboard_write'}


def _load(path: Path):
    value=json.loads(read_private_text(path))
    if not isinstance(value,dict):raise ValueError('Invalid Node configuration')
    return value


class NodeCompanion:
    """Serialized dispatch with a durable pre-effect fence, not automatic retry.

    An interrupted operation remains unknown across restart. A new transport nonce
    cannot repeat an existing operation, even after a response is lost. Journals
    contain request fingerprints and outcome metadata, never commands/file bodies.
    A dedicated process lease must be held by the server for its whole lifetime.
    """
    def __init__(self, directory: Path, dispatcher: Callable | None=None):
        self.directory=directory.resolve()
        self.config_path=self.directory/'node.json'
        self.lock=RLock();self.execution_lock=RLock();self.active_operation=None
        config=_load(self.config_path)
        self.identity=(config['node_id'],config['owner_id'],config['workspace'],config['credential_env'],config.get('authorization_generation',config['node_id']))
        token=os.environ.get(config['credential_env'],'')
        if config.get('managed_credential'):token=read_private_text(self.directory/'device.key')
        self.verifier=RemoteNodeRequestVerifier(token)
        self.invitation=None
        self.dispatcher=dispatcher or self._dispatch
        self.desktop=None
        self.ledger = EffectLedger(self.directory, config['node_id'])

    def handle(self, body: bytes, headers) -> dict:
        response=self._handle(body,headers)
        output=response.get('output')
        if response.get('execution_state')=='observed' and isinstance(output,dict) and 'resources' in output:
            # Driver queries may take time. A concurrent stop must retain access to the control lock.
            output['resources'].update(placement_resources(self.identity[2]))
            current=_load(self.config_path)
            if current['node_id']!=self.identity[0] or 'status' not in current['actions']:
                raise PermissionError('Status scope changed during observation')
        return response

    def _handle(self, body, headers):
        with self.lock:
            request=json.loads(body)
            observing=isinstance(request,dict) and request.get('action') in ('status','operation_status')
            config=_load(self.config_path)
            if not observing and (not config.get('enabled') or config.get('stopped')):
                raise PermissionError('Node disabled or emergency-stopped')
            identity=(config['node_id'],config['owner_id'],config['workspace'],config['credential_env'],config.get('authorization_generation',config['node_id']))
            if identity[:4]!=self.identity[:4] or (not observing and identity!=self.identity):
                raise PermissionError('Node identity changed; restart required')
            nonce=headers.get('X-AIBA-Nonce','');timestamp=headers.get('X-AIBA-Timestamp','')
            signature=headers.get('X-AIBA-Signature','')
            if not self.verifier.verify('POST','/v1/action',body,timestamp,nonce,signature):
                raise PermissionError('Invalid or replayed Node request')
            now=int(time.time())
            self.ledger.nonce(hashlib.sha256(nonce.encode()).hexdigest(), int(timestamp)+self.verifier.max_skew, now)
            if not isinstance(request,dict) or set(request)-{'requirements'}!={'node_id','operation_id','action','arguments'}:
                raise ValueError('Expected node_id, operation_id, action and arguments')
            if request['node_id']!=config['node_id']:raise PermissionError('Wrong target Node identity')
            operation=request['operation_id'];action=request['action'];arguments=request['arguments']
            if not isinstance(operation,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',operation):
                raise ValueError('Invalid operation identity')
            if not isinstance(action,str) or action not in ACTIONS or not isinstance(arguments,dict):
                raise ValueError('Unsupported Node action')
            if action not in config['actions']:raise PermissionError('Action outside owner-provisioned scope')
            requirements=request.get('requirements',{})
            validate_requirements(requirements)
            if requirements and action in ('status','operation_status','stop','revoke'):
                raise ValueError('Resource requirements apply only to work')
            if action in ('status','operation_status'):
                result=self.dispatcher(action,arguments,config)
                if not isinstance(result,ToolResult):raise TypeError('Invalid Node observation')
                return {**asdict(result),'outcome':result.outcome,'node_id':self.identity[0],
                    'operation_id':operation,'execution_state':'observed','replayed':False,'observed_at':now}
            fingerprint=hashlib.sha256(json.dumps(request,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            record=self.ledger.get(operation)
            if record is not None:
                if record['fingerprint']!=fingerprint:raise PermissionError('Operation identity conflict')
                return {'node_id':self.identity[0],'operation_id':operation,'replayed':True,
                        'recorded_at':record.get('finished_at',record['started_at']),'execution_state':record['state'],
                        'outcome':record['outcome'],'ok':record['outcome'] in ('verified_success','reported_success')}
            record={'fingerprint':fingerprint,'outcome':'unknown','state':'attempted','started_at':now}
            self.ledger.start(operation,record)  # Must succeed before any external effect.
        try:
            if action in ('status','operation_status','stop','revoke'):
                result=self.dispatcher(action,arguments,config)
            else:
                with self.execution_lock:
                    if not self._authorized(config,action):
                        result=ToolResult(False,error='Node authority changed before execution',dispatched=False)
                    elif requirements and not fits(placement_resources(config['workspace']),requirements):
                        result=ToolResult(False,error='Device no longer meets the approved resource requirements',dispatched=False)
                    else:
                        with self.lock:
                            if not self._authorized(config,action):raise PermissionError('Authority changed before dispatch')
                            self.active_operation=operation
                        try:result=self.dispatcher(action,arguments,config)
                        finally:
                            with self.lock:self.active_operation=None
            if not isinstance(result,ToolResult):raise TypeError('Invalid Node result')
        except Exception:
            result=ToolResult(False,error='Node action interrupted; inspect destination before retry',dispatched=True)
        with self.lock:
            outcome=result.outcome
            record.update(outcome=outcome,state='finished',finished_at=int(time.time()))
            self.ledger.finish(operation,record)
            return {**asdict(result),'outcome':outcome,'node_id':self.identity[0],
                    'operation_id':operation,'execution_state':'finished','replayed':False}

    def _authorized(self, original, action):
        try:
            current=_load(self.config_path)
            return (current.get('enabled') is True and not current.get('stopped')
                and current.get('authorization_generation',current['node_id'])==original.get('authorization_generation',original['node_id'])
                and all(current.get(key)==original.get(key) for key in ('node_id','owner_id','workspace','credential_env'))
                and action in current.get('actions',[]))
        except Exception:return False

    def _path(self, raw, config):
        if not isinstance(raw,str):raise ValueError('Expected a file path')
        root=Path(config['workspace']).resolve()
        path=Path(raw).expanduser()
        if not path.is_absolute():path=root/path
        # Reject aliases before canonicalization; existing HostFiles pins parents
        # again during execution and verification to protect check/use boundaries.
        current=path
        while current!=current.parent:
            if current.is_symlink() or getattr(current,"is_junction",lambda: False)():raise PermissionError('Linked host path refused')
            current=current.parent
        path=path.resolve()
        if not path.is_relative_to(root):raise PermissionError('Path outside owner-provisioned host root')
        if path.is_relative_to(self.directory) or self.directory.is_relative_to(path):
            raise PermissionError('Node control data is not an execution target')
        return str(path)

    def _dispatch(self, action, arguments, config):
        if action in ('stop','revoke'):
            if arguments:raise ValueError('Control action takes no arguments')
            with self.lock:
                current=_load(self.config_path)
                if not self._authorized(config,action):raise PermissionError('Control authority changed')
                current.update(enabled=False,stopped=True,authorization_generation=uuid.uuid4().hex)
                if action=='revoke':current.update(actions=[],credential_env='')
                write_private_text(self.config_path,json.dumps(current))
                permission_disabled=_load(self.config_path)==current
            # Allow an active command to observe cancellation without holding the
            # journal lock; do not claim complete interruption while work remains.
            stopped=self.execution_lock.acquire(timeout=3)
            if stopped:self.execution_lock.release()
            return ToolResult(True,{'new_dispatch_disabled':permission_disabled,
                'active_execution_stopped':stopped,'scope':'node_execution_control'},
                verified=True if permission_disabled and stopped else None)
        if action in ('status','operation_status'):
            with self.lock:return self._observe(action,arguments,config)
        return self._execute_action(action,arguments,config)

    def _observe(self, action, arguments, config):
        if action=='operation_status':
            if set(arguments)!={'operation_id'}:raise ValueError('Expected operation_id')
            record=self.ledger.get(arguments['operation_id'])
            return ToolResult(True,{'operation_id':arguments['operation_id'],
                'outcome':record['outcome'] if record else 'unknown',
                'execution_state':record['state'] if record else 'not_recorded',
                'scope':'durable_execution_record_only'},verified=True)
        if action=='status':
            if arguments:raise ValueError('Status takes no arguments')
            ready=bool(config.get('enabled') and not config.get('stopped'))
            state='stopped' if not ready else ('busy' if self.active_operation else 'ready')
            try:load=list(os.getloadavg())
            except (AttributeError,OSError):load=None
            return ToolResult(True,{'node_id':config['node_id'],'actions':config['actions'],
                'available':state=='ready','state':state,'active_operation_id':self.active_operation,
                'pending_unknown':self.ledger.unknown(),
                'resources':{'platform':platform.system(),'architecture':platform.machine(),
                    'load_average':load},
                'telemetry':'measured_local_observation; null values unavailable'},verified=True)
        raise ValueError('Unsupported observation')

    def _execute_action(self,action,arguments,config):
        if action.startswith('host_'):
            args=dict(arguments);args['path']=self._path(args.get('path'),config)
            files=HostFiles(roots=[config["workspace"]],protected_roots=[self.directory])
            handler={'host_read':files.read,'host_write':files.write,'host_delete':files.delete}[action]
            result=handler(**args)
            if result.ok:
                if action=='host_write':result.verified=files.verify_write(args,result)
                elif action=='host_delete':result.verified=files.verify_delete(args,result)
                else:result.verified=True
            return result
        if action=='terminal':
            if set(arguments)-{'command','expected_files'} or not isinstance(arguments.get('command'),str):raise ValueError('Expected command')
            expected=arguments.get('expected_files',[])
            if not isinstance(expected,list) or len(expected)>20:raise ValueError('Bounded expected files required')
            for item in expected:
                if not isinstance(item,dict) or set(item)!={'path','content'} or not isinstance(item['content'],str):
                    raise ValueError('Exact file postconditions required')
                self._path(item['path'],config)

            policy=SecurityPolicy(Path(config['workspace']),self.directory/'terminal-policy.json')
            environment={name:os.environ[name] for name in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','TEMP','TMP','LANG') if name in os.environ}
            result=Sandbox(Path(config['workspace']),30,policy,environment=environment,execution_probe=lambda:self._authorized(config,'terminal')).run_shell(arguments['command'])
            # Exit status is observed; arbitrary command goal is not independently verified.
            if result.evidence is None:result.evidence={'scope':'process_exit_only'}
            if result.ok and expected:
                files=HostFiles(roots=[config['workspace']],protected_roots=[self.directory])
                try:
                    result.verified=all(files.verify_write({**item,'path':self._path(item['path'],config)},result) for item in expected)
                    result.ok=result.verified
                    if not result.ok:result.error='Command ran but exact host-file postconditions did not match'
                    result.evidence={'scope':'exact_host_file_postconditions','count':len(expected)}
                except Exception:
                    result.ok=False;result.verified=None;result.dispatched=True
                    result.error='Command ran but file verification was unavailable; inspect before retry'

            if not result.ok and not (isinstance(result.output,dict) and 'returncode' in result.output):
                result.dispatched=True  # Timeout/transport failure cannot prove absence of effects.
            return result
        if self.desktop is not None:
            return _desktop_action(self.desktop,self.directory,action,arguments)
        import multiprocessing
        context = multiprocessing.get_context('spawn')
        receiver, sender = context.Pipe(duplex=False)
        capture = self.directory/('capture-'+uuid.uuid4().hex+'.png') if action=='screenshot' else None
        worker = context.Process(target=_desktop_worker,
                                 args=(sender,self.directory,config,action,arguments,capture),daemon=True)
        try:
            worker.start()
            sender.close()
            deadline = time.monotonic() + 15
            while self._authorized(config,action) and time.monotonic() < deadline:
                if receiver.poll(0.1):
                    return receiver.recv()
            return ToolResult(False,error='Desktop action interrupted. Inspect the device before retrying.',
                              dispatched=True)
        finally:
            sender.close()
            receiver.close()
            if worker.pid is not None:
                if worker.is_alive():worker.terminate()
                worker.join(0.5)
                if worker.is_alive():
                    worker.kill()
                    worker.join()
                worker.close()
            if capture is not None:capture.unlink(missing_ok=True)


def _desktop_worker(sender,directory,config,action,arguments,capture):
    from computer.node import ComputerNodeGate
    from computer.controller import ComputerController
    try:
        gate=ComputerNodeGate(directory/'desktop.json',enabled=True,
            allow_clipboard=config.get('allow_clipboard',False))
        controller=ComputerController(gate)
        sender.send(_desktop_action(controller,directory,action,arguments,capture))
    finally:
        sender.close()


def _desktop_action(controller,directory,action,arguments,capture=None):
    args=dict(arguments)
    if action=='screenshot':
        if args:raise ValueError('Screenshot takes no destination path')
        import base64
        from tools.workspace_io import binary_reader
        temporary=capture or directory/('capture-'+uuid.uuid4().hex+'.png')
        write_private_text(temporary,'')
        try:
            result=controller.screenshot(str(temporary))
            if result.ok:
                with binary_reader(temporary) as stream:data=stream.read(MAX_BODY+1)
                if not data or len(data)>MAX_BODY:raise ValueError('Screenshot exceeds response limit')
                result.output={'image_base64':base64.b64encode(data).decode(),'scope':'captured_image_only'}
                result.verified=True
            return result
        finally:temporary.unlink(missing_ok=True)
    if action=='hotkey':
        keys=args.get('keys')
        if set(args)!={'keys'} or not isinstance(keys,list) or not 1<=len(keys)<=8 or any(not isinstance(key,str) for key in keys):
            raise ValueError('Expected bounded hotkey key list')
        result=controller.hotkey(*keys)
    else:result=getattr(controller,'keypress' if action=='press' else action)(**args)
    if not result.ok and result.verified is not False:result.dispatched=True
    return result


def make_server(node: NodeCompanion, host='127.0.0.1', port=8766, cert=None, key=None):
    if host not in ('127.0.0.1','::1') and not (cert and key):
        raise ValueError('Remote Node listeners require owner-provisioned TLS certificate and key')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass  # No paths, arguments, tokens or payloads in diagnostics.
        def do_POST(self):
            self.connection.settimeout(15)
            try:
                if self.path not in ('/v1/action','/v1/pair') or self.headers.get('Transfer-Encoding'):
                    raise ValueError('Unsupported request')
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=MAX_BODY:raise ValueError('Request size refused')
                body=self.rfile.read(length)
                if len(body)!=length:raise ValueError('Incomplete request')
                if self.path=='/v1/pair':
                    if node.invitation is None:raise PermissionError('Pairing unavailable')
                    result=node.invitation.claim(json.loads(body),node)
                else:result=node.handle(body,self.headers)
                status=200
            except PermissionError:result={'error':'Node authorization refused'};status=403
            except (ValueError,TypeError,KeyError):result={'error':'Invalid Node request'};status=400
            except Exception:result={'error':'Node outcome unknown; reconcile operation before retry'};status=500
            payload=json.dumps(result).encode()
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
    import socket
    class NodeHTTPServer(ThreadingHTTPServer):
        address_family=socket.AF_INET6 if ":" in host else socket.AF_INET
        slots=BoundedSemaphore(8)
        def process_request(self,request,client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request);return
            try:super().process_request(request,client_address)
            except BaseException:self.slots.release();raise
        def process_request_thread(self,request,client_address):
            try:super().process_request_thread(request,client_address)
            finally:self.slots.release()

    server=NodeHTTPServer((host,port),Handler)
    try:
        if bool(cert)!=bool(key):raise ValueError("Both TLS certificate and key are required")
        if cert and key:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert,key);server.socket=context.wrap_socket(server.socket,server_side=True)
        return server
    except BaseException:
        server.server_close();raise


def serve(node: NodeCompanion, host='127.0.0.1', port=8766, cert=None, key=None):
    with ProfileLease(node.directory):
        node=NodeCompanion(node.directory)
        with make_server(node,host,port,cert,key) as server:
            server.serve_forever(poll_interval=.25)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--owner',required=True)
    init.add_argument('--workspace',type=Path,required=True);init.add_argument('--credential-env',default='')
    init.add_argument('--allow',action='append',choices=sorted(ACTIONS),default=[])
    connect=sub.add_parser('connect',help='Provision an owner-scoped device binding in an Agent profile')
    connect.add_argument('--owner',required=True);connect.add_argument('--workspace',required=True)
    connect.add_argument('--device-id',required=True);connect.add_argument('--endpoint',required=True)
    connect.add_argument('--node-id',required=True);connect.add_argument('--credential-env',required=True)
    connect.add_argument('--allow',action='append',choices=sorted(ACTIONS),required=True)
    connect.add_argument('--cert-sha256',default='');connect.add_argument('--allow-loopback',action='store_true')
    recover=sub.add_parser('ledger-recover',help='Import historical records into a new disabled Node identity')
    recover.add_argument('file',type=Path);recover.add_argument('--retired-node',required=True)
    sub.add_parser('ledger-archive')
    for command in ('ledger-backup','ledger-restore'):
        sub.add_parser(command).add_argument('file',type=Path)
    private=sub.add_parser('serve-private',help='Serve on a private tailnet with automatic HTTPS')
    private.add_argument('--invite',action='store_true',help='Issue a five-minute dashboard invitation')
    listener=sub.add_parser('serve');listener.add_argument('--host',default='127.0.0.1')
    listener.add_argument('--port',type=int,default=8766);listener.add_argument('--cert');listener.add_argument('--key')
    for command in ('enable','disable','stop','revoke'):sub.add_parser(command)
    args=parser.parse_args(argv);directory=args.data.resolve();directory.mkdir(parents=True,exist_ok=True)
    path=directory/'node.json'
    if args.command=='connect':
        from computer.devices import provision_device
        try:
            provision_device(directory/'node-devices.json',owner=args.owner,workspace=args.workspace,
                device_id=args.device_id,endpoint=args.endpoint,node_id=args.node_id,
                credential_env=args.credential_env,actions=args.allow,cert_sha256=args.cert_sha256,
                allow_loopback=args.allow_loopback)
        except MaintenanceBusy:parser.error('Device configuration is busy or profile maintenance is active. Retry after it finishes.')
        print('Owner-scoped device binding provisioned; remote actions require exact owner approval.')
    elif args.command.startswith('ledger-'):
        with ProfileLease(directory):
            ledger=EffectLedger(directory,_load(path)['node_id'])
            if args.command=='ledger-recover':
                config=_load(path)
                if config.get('enabled') or not config.get('managed_credential'):
                    raise ValueError('Initialize a fresh disabled managed Node before recovering history')
                ledger.restore(args.file,retired_node=args.retired_node)
            elif args.command=='ledger-backup':ledger.backup(args.file)
            elif args.command=='ledger-restore':ledger.restore(args.file)
            else:print(f'Archived {ledger.archive()} finished operation records.')
    elif args.command=='init':
        if path.exists():parser.error('Node already provisioned')
        workspace=args.workspace.resolve();workspace.mkdir(parents=True,exist_ok=True)
        if directory.is_relative_to(workspace) or workspace.is_relative_to(directory):parser.error('Workspace and Node data must be separate')
        if args.credential_env and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',args.credential_env):parser.error('Invalid credential environment reference')
        config={'node_id':uuid.uuid4().hex,'owner_id':args.owner,'workspace':str(workspace),
                'credential_env':args.credential_env,'actions':sorted(set(args.allow)),
                'enabled':False,'stopped':False,'authorization_generation':uuid.uuid4().hex}
        if not args.credential_env:
            import secrets
            write_private_text(directory/'device.key',secrets.token_urlsafe(32))
            config['managed_credential']=True
        desktop_actions=set(args.allow)-{'status','operation_status','stop','revoke','host_read','host_write','host_delete','terminal'}
        if desktop_actions:
            from computer.node import ComputerNodeGate
            mapping={'screenshot':'screen','click':'mouse','move':'mouse','drag':'mouse',
                     'press':'keyboard','hotkey':'keyboard','type_text':'keyboard'}
            capabilities=sorted({str(mapping.get(action,action)) for action in desktop_actions})
            gate=ComputerNodeGate(directory/'desktop.json')
            gate.pair('node-desktop',capabilities=capabilities)
            config['allow_clipboard']=bool(desktop_actions & {'clipboard_read','clipboard_write'})
        write_private_text(directory/'terminal-policy.json',json.dumps({'version':1,'tools':{}}))
        write_private_text(path,json.dumps(config))
        print('Node '+config['node_id']+' provisioned disabled. Enable explicitly before serving.')
    elif args.command=='serve-private':
        from computer.private_pairing import serve_private
        with ProfileLease(directory):
            node=NodeCompanion(directory)
            with make_server(node,port=0) as server:serve_private(node,server,args.invite)
    elif args.command=='serve':
        with ProfileLease(directory):
            with make_server(NodeCompanion(directory),args.host,args.port,args.cert,args.key) as server:
                server.serve_forever(poll_interval=.25)
    else:
        config=_load(path)
        if args.command=='enable':config.update(enabled=True,stopped=False)
        else:config['enabled']=False
        if args.command in ('stop','revoke'):
            config['stopped']=True;config['authorization_generation']=uuid.uuid4().hex
        if args.command=='revoke':
            config['actions']=[];config['credential_env']='';config['authorization_generation']=uuid.uuid4().hex
        write_private_text(path,json.dumps(config));print('Node '+args.command+' completed.')


if __name__=='__main__':main()
