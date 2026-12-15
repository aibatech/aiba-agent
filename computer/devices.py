"""Owner-bound device actions through trusted, locally provisioned Node bindings."""
from __future__ import annotations
from copy import deepcopy
import json
import os
import re
import time
from threading import RLock
from pathlib import Path
from approvals.manager import ApprovalManager
from computer.companion import ACTIONS,MAX_BODY
from computer.resource_inventory import fits,validate_requirements
from computer.remote_transport import RemoteNodeTransport
from security.private_file import read_private_text,write_private_text
from operations.maintenance import ProfileLease
from tools.base import ToolResult


def load_devices(path):
    try:value=json.loads(read_private_text(path))
    except FileNotFoundError:return {}
    if not isinstance(value,dict):raise ValueError('Invalid owner-provisioned device registry')
    return value


def provision_device(path, *, owner, workspace, device_id, endpoint, node_id, credential_env,
                     actions, cert_sha256='', allow_loopback=False, encrypted_credential=None):
    """Trusted operator entry point only; never exposed to model arguments."""
    if type(allow_loopback) is not bool:raise ValueError("Explicit boolean loopback opt-in required")
    for identifier in (owner,workspace,device_id,node_id):
        if not isinstance(identifier,str) or not 1<=len(identifier)<=128:raise ValueError('Bounded device identity required')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',credential_env):raise ValueError('Credential reference required')
    if not isinstance(actions,list) or not actions or any(action not in ACTIONS for action in actions):
        raise ValueError('Explicit supported action scopes required')
    RemoteNodeTransport(endpoint,'validation-only-token-'+'x'*32,cert_sha256,allow_loopback=allow_loopback,node_id=node_id)
    path=Path(path).parent.resolve()/Path(path).name
    key=json.dumps([owner,workspace,device_id],separators=(',',':'))
    # Cooperate with offline erasure/restore, and serialize registry writers.
    with ProfileLease(path.parent,runtime=True), ProfileLease(path.parent/'.node-bindings'):
        config=load_devices(path)
        config[key]={'endpoint':endpoint,'node_id':node_id,'credential_env':credential_env,
                     'actions':sorted(set(actions)),'cert_sha256':cert_sha256,'allow_loopback':allow_loopback}
        if encrypted_credential:config[key]['encrypted_credential']=encrypted_credential
        write_private_text(path,json.dumps(config))


def device_credential(binding):
    if binding.get('encrypted_credential'):
        from models.credentials import CredentialCipher
        return CredentialCipher().decrypt(binding['encrypted_credential']) or ''
    return os.environ.get(binding['credential_env'],'')


class DeviceActions:
    def __init__(self,path,owner,approvals,tasks,*,permitted=None):
        self.path=Path(path);self.owner=owner;self.approvals=approvals;self.tasks=tasks
        self.observations={};self.observation_lock=RLock();self.permitted=permitted

    def report(self,workspace):
        owner=self.owner()
        if not isinstance(owner,str) or not owner:return ToolResult(False,error='Authenticated owner required')
        try:
            devices=[]
            for key,binding in load_devices(self.path).items():
                scope=json.loads(key)
                if isinstance(scope,list) and len(scope)==3 and scope[:2]==[owner,workspace]:
                    devices.append({'device_id':scope[2],'node_id':binding['node_id'],
                        'actions':binding['actions'],'endpoint':binding['endpoint'],
                        'credential_available':bool(binding.get('encrypted_credential') or os.environ.get(binding['credential_env'],'')),'availability':'unknown until authenticated device observation'})
            return ToolResult(True,{'devices':devices,'source':'owner_provisioned_bindings'},verified=True)
        except Exception:return ToolResult(False,error='Device registry unavailable')

    def select(self, workspace, action, min_cpus=1, min_memory_bytes=0, model=None, min_disk_bytes=0, min_gpu_bytes=0):
        requirements={'min_cpus':min_cpus,'min_memory_bytes':min_memory_bytes,'model':model,'min_disk_bytes':min_disk_bytes,'min_gpu_bytes':min_gpu_bytes}
        try:validate_requirements(requirements)
        except ValueError as error:return ToolResult(False,error=str(error))
        if action not in ACTIONS:return ToolResult(False,error='Supported action required')
        report=self.report(workspace)
        if not report.ok:return report
        candidates=[]
        for device in report.output['devices']:
            if not {'status',action}.issubset(device['actions']) or not device['credential_available']:
                continue
            result=self.observe(workspace,device['device_id'])
            if not result.ok:continue
            state=result.output['observation']
            resources=state.get('resources') or {}
            cores=resources.get('logical_cpus')
            memory=resources.get('available_memory_bytes')
            if state.get('state')!='ready' or not fits(resources,requirements):continue
            candidates.append({'device_id':device['device_id'],'logical_cpus':cores,
                               'available_memory_bytes':memory,'observed_at':result.output['observed_at']})
        candidates.sort(key=lambda row:(-(row['available_memory_bytes'] or 0),-row['logical_cpus'],row['device_id']))
        return ToolResult(True,{'recommendation':candidates[0] if candidates else None,'eligible':candidates,
                                'scope':'observed_capacity_only'},verified=True)

    def observe(self,workspace,device_id):
        owner=self.owner()
        if not isinstance(owner,str) or not owner:return ToolResult(False,error='Authenticated owner required')
        try:
            key=json.dumps([owner,workspace,device_id],separators=(',',':'))
            binding=load_devices(self.path).get(key)
            if not isinstance(binding,dict) or 'status' not in binding.get('actions',[]):
                raise ValueError('No owner-provisioned device observation scope')
            cache_key=(key,ApprovalManager.action_fingerprint('device_binding',binding))
            with self.observation_lock:
                previous=self.observations.get(cache_key)
                if previous and time.monotonic()-previous[0]<5:
                    result=deepcopy(previous[1]);result.output['cached']=True
                    return result
            token=device_credential(binding)
            if len(token)<32:return ToolResult(False,{'state':'unknown'},error='Device credential is missing or too short on the AIBA host')
            response=RemoteNodeTransport(binding['endpoint'],token,binding.get('cert_sha256',''),
                timeout_s=3,allow_loopback=binding.get('allow_loopback',False),node_id=binding['node_id']).call('status',{})
            if response.get('verified') is not True or response.get('outcome')!='verified_success' or not isinstance(response.get('output'),dict):
                raise ValueError('Unverified Node observation')
            result=ToolResult(True,{'device_id':device_id,'observation':response['output'],
                'observed_at':response.get('observed_at',time.time()),'received_at':time.time(),'cached':False},verified=True,evidence={'scope':'device_status_observation_only'})
            with self.observation_lock:
                if len(self.observations)>=256:self.observations.pop(next(iter(self.observations)))
                self.observations[cache_key]=(time.monotonic(),deepcopy(result))
            return result
        except Exception:
            return ToolResult(False,{'state':'unknown','observed_at':time.time()},
                error='Device observation unavailable. Check its service, scoped credential reference, TLS trust, Node identity and status permission.')

    def act(self,workspace,device_id,action,arguments,operation_id,requirements=None):
        owner=self.owner()
        if not isinstance(owner,str) or not owner:return ToolResult(False,error='Authenticated owner required')
        dispatched=False
        try:
            if not all(isinstance(value,str) and 1<=len(value)<=128 for value in (workspace,device_id)):
                raise ValueError('Owned device scope required')
            if not isinstance(operation_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',operation_id):
                raise ValueError('Stable operation identity required')
            if action not in ACTIONS or not isinstance(arguments,dict):raise ValueError('Supported action required')
            arguments=json.loads(json.dumps(deepcopy(arguments),allow_nan=False))
            if len(json.dumps(arguments).encode())>MAX_BODY//2:raise ValueError('Bounded device action required')
            key=json.dumps([owner,workspace,device_id],separators=(',',':'))
            binding=load_devices(self.path).get(key)
            if not isinstance(binding,dict) or action not in binding.get('actions',[]):
                raise ValueError('No owner-provisioned device capability')
            operation={'owner':owner,'workspace':workspace,'device_id':device_id,
                'action':action,'arguments':arguments,'operation_id':operation_id,'binding':binding}
            if requirements is not None:
                validate_requirements(requirements)
                requirements=deepcopy(requirements)
                if requirements:operation['requirements']=requirements
            if binding.get('encrypted_credential'):
                operation['binding']={k:v for k,v in binding.items() if k!='encrypted_credential'}
                operation['binding']['credential_fingerprint']=ApprovalManager.action_fingerprint('device_credential',{'sealed':binding['encrypted_credential']})
            if not self.approvals.approve_exact('device_action',deepcopy(operation),f"Device {device_id} at {binding['endpoint']}: {action}; operation {operation_id}. Review arguments and device OS-account authority."):
                return ToolResult(False,error='Exact owner device approval required',dispatched=False)
            if self.permitted is not None and not self.permitted():
                return ToolResult(False,error='Device action disabled while approval was pending',dispatched=False)
            if load_devices(self.path).get(key)!=binding:
                return ToolResult(False,error='Device authority changed during approval',dispatched=False)
            token=device_credential(binding)
            client=RemoteNodeTransport(binding['endpoint'],token,binding.get('cert_sha256',''),
                allow_loopback=binding.get('allow_loopback',False),node_id=binding['node_id'])
            # Reuse the runtime journal, not a second task/retry framework.
            task=self.tasks.operation_task(owner,json.dumps(['node',workspace,device_id,operation_id]))
            if self.tasks.actions(task):
                return ToolResult(False,{'task_id':task,'actions':self.tasks.actions(task)},
                    error='Device operation already attempted; inspect the recorded outcome and destination before any new action',dispatched=True)
            fingerprint=ApprovalManager.action_fingerprint('device_operation',{'owner':owner,'workspace':workspace,'device_id':device_id,'operation_id':operation_id})
            generation=self.tasks.execution_token(task)
            attempt=self.tasks.action_start(task,'device_action',fingerprint,generation)
            try:
                dispatched=True
                response=client.call(action,arguments,operation_id=operation_id,**({'requirements':requirements} if requirements else {}))
                if response.get('replayed'):
                    result=ToolResult(True,{'historical_record':response,'task_id':task},
                        evidence={'scope':'historical_operation_only'},dispatched=True)
                else:
                    if type(response.get('ok')) is not bool or (response.get('verified') is not None and type(response.get('verified')) is not bool):
                        raise ValueError('Invalid Node outcome')
                    result=ToolResult(response['ok'],response.get('output'),response.get('error'),
                        verified=response.get('verified'),dispatched=True,
                        evidence={'scope':'node_adapter_observation','node_id':binding['node_id'],'operation_id':operation_id})
                    if result.outcome!=response.get('outcome'):raise ValueError('Inconsistent Node outcome')
            except Exception:
                result=ToolResult(False,{'task_id':task},error='Node response unavailable; inspect operation and destination before retry',dispatched=True)
            with self.observation_lock:self.observations.clear()
            result.evidence={**(result.evidence or {}),"task_id":task}
            self.tasks.action_result(task,fingerprint,result,result.ok and result.verified is True,attempt)
            if not self.tasks.finish(task,result.outcome,status='complete' if result.ok and result.verified is True else 'partial',execution_token=generation):
                return ToolResult(False,error='Task generation changed; inspect the recorded Node outcome',dispatched=True)
            return result
        except Exception:
            return ToolResult(False,error='Device action refused; check owned binding, scoped credentials and journal',dispatched=dispatched)
