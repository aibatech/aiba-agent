"""Uniform security contract for external messaging surfaces."""
from __future__ import annotations
from abc import ABC,abstractmethod
import uuid
from tools.base import ToolResult
from approvals.manager import ApprovalManager


def claim_inbound(agent,channel,principal,event_id):
    """Fence a redelivered event before it can run the agent's tools twice."""
    tasks=getattr(agent,'tasks',None)
    if tasks is None or event_id is None:return True
    task=tasks.operation_task(f'{channel}:{principal}','inbound:'+str(event_id))
    fp=ApprovalManager.action_fingerprint('connector_receive',{'channel':channel,'event_id':str(event_id)})
    try:tasks.action_start(task,'connector_receive',fp)
    except ValueError:return False
    # No implicit replay, including a crash before or during agent.handle.
    tasks.finish(task,'Inbound event claimed; inspect conversation before replay','partial')
    return True


def deliver_once(agent,channel,recipient,payload,send,verify=None,*,operation_id=None,receipt_key=None,principal=None):
    """Journal before sending. Neither readback failure nor a timeout resends.

    Callers retain operation_id across retries. Without one this is a new explicit
    send. The ordinary TaskStore/owner erasure/reconciliation boundary is reused.
    """
    owner=f'{channel}:{principal if principal is not None else recipient}'
    tasks=getattr(agent,'tasks',None)
    fingerprint=ApprovalManager.action_fingerprint('connector_send',payload)
    task=None;attempt=None
    if tasks is not None:
        task=tasks.operation_task(owner,'outbound:'+(operation_id or uuid.uuid4().hex))
        actions=tasks.actions(task)
        if actions:
            previous=actions[0]
            if previous['fingerprint']!=fingerprint:
                return ToolResult(False,error='Delivery identity already bound to different content',dispatched=False)
            if previous['status']!='retryable':
                return ToolResult(previous['outcome'] in {'reported_success','verified_success'},
                                  {'task_id':task,'replayed':False,'outcome':previous['outcome']},
                                  verified=True if previous['status']=='verified' else None,dispatched=False)
        try:attempt=tasks.action_start(task,'connector_send',fingerprint)
        except ValueError:return ToolResult(False,{'task_id':task},error='Delivery already claimed; inspect before retrying',dispatched=False)
    try:
        receipt=send(payload)
        result=ToolResult(True,dispatched=True)
        if receipt_key is not None and tasks is not None:
            key=receipt_key(receipt)
            if key:tasks.bind_delivery_receipt(task,fingerprint,attempt,key)
        if verify is not None:
            try:
                observed=verify(receipt)
                if observed is True:result.verified=True
                elif observed is False:result.verified=False;result.ok=False
            except Exception:pass  # A read timeout must never repeat a POST.
        result.evidence={'source':'message_readback' if result.verified is not None else 'provider_receipt','scope':'message_record' if result.verified is True else 'delivery_not_verified'}
    except Exception:
        result=ToolResult(False,error='Message outcome unknown; inspect destination before retrying',dispatched=True)
    result.output={'task_id':task,'outcome':result.outcome}
    if tasks is not None:
        tasks.action_result(task,fingerprint,result,result.verified is True,attempt)
        current=tasks.actions(task)[0]
        if current['outcome']=='verified_success':
            result.ok=True;result.verified=True;result.output['outcome']='verified_success'
    return result

class MessagingAdapter(ABC):
    channel="unknown"
    def __init__(self,agent,allowed_principals:set[str]):
        self.agent=agent
        self.allowed_principals={str(x) for x in allowed_principals if str(x)}
        if not self.allowed_principals:
            raise ValueError(f"{self.channel} owner allowlist must not be empty")
    def authorized(self,principal:str)->bool:return str(principal) in self.allowed_principals
    def user_id(self,principal:str)->str:return f"{self.channel}:{principal}"
    def handle_text(self,principal:str,text:str)->str|None:
        if not self.authorized(principal) or not str(text).strip():return None
        # External adapters deliberately use the ordinary remote/non-interactive
        # path. They never auto-approve approval-requiring tools.
        return self.agent.handle(str(text).strip(),user_id=self.user_id(principal),onboard=True)
    @classmethod
    @abstractmethod
    def enabled(cls)->bool: ...
    @abstractmethod
    def send(self,recipient:str,text:str)->None: ...
