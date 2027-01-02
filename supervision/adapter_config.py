"""Strict owner-authored adapter configuration; credentials are references only."""
import json
from supervision.http_adapter import HTTPAgentAdapter
from supervision.reference_adapter import ReferenceAdapter

def build_adapter(config, *, path=None):
    if not isinstance(config,dict): raise ValueError('Adapter configuration must be an object')
    kind=config.get('type','reference')
    if kind in {'openclaw','compatible','hermes'}:
        from supervision.vendor_adapters import ChatAgentAdapter,HermesAgentAdapter
        allowed={'type','endpoint','credential_env','allow_loopback'} | ({'target'} if kind!='hermes' else set())
        if set(config)-allowed:raise ValueError('Unknown documented adapter setting')
        if kind=='hermes':return HermesAgentAdapter(config['endpoint'],config['credential_env'],config.get('allow_loopback',False))
        return ChatAgentAdapter(config['endpoint'],config['credential_env'],config['target'],config.get('allow_loopback',False),kind)
    if kind=='inbox':
        from supervision.inbox import InboxAdapter
        if path is None or set(config)!={'type'}:
            raise ValueError('Inbox uses only the trusted local workforce database')
        return InboxAdapter(path)
    if kind=='http':
        if set(config)-{'type','endpoint','credential_env','allow_loopback'}: raise ValueError('Unknown HTTP adapter setting')
        return HTTPAgentAdapter(config['endpoint'],config['credential_env'],config.get('allow_loopback',False))
    if kind=='reference':
        if set(config)-{'type','operation','text'}: raise ValueError('Unknown reference adapter setting')
        return ReferenceAdapter(config['operation'],config['text'])
    raise ValueError('Unsupported adapter type')

def load_config(path):
    with path.open('rb') as stream: raw=stream.read(65537)
    if len(raw)>65536: raise ValueError('Adapter configuration exceeds limit')
    return json.loads(raw)
