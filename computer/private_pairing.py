"""Interactive enrolment over an owner's private Tailscale HTTPS service."""
import base64
import hmac
import http.client
import json
import re
import secrets
import shutil
import subprocess
import time

from security.private_file import read_private_text


def encode(fields):
    return base64.urlsafe_b64encode(json.dumps(fields,separators=(',',':')).encode()).decode()


def invitation_fields(invitation):
    if not isinstance(invitation,str) or len(invitation)>4096:
        raise ValueError('Invalid pairing invitation')
    data=json.loads(base64.b64decode(invitation,altchars=b'-_',validate=True))
    if not isinstance(data,dict) or set(data)!={'host','node','code','actions'}:
        raise ValueError('Invalid pairing fields')
    if not re.fullmatch(r'[a-z0-9-]{1,63}\.[a-z0-9-]{1,63}\.ts\.net',data['host']):
        raise ValueError('Expected a private tailnet hostname')
    if not re.fullmatch(r'[a-f0-9]{32}',data['node']) or not re.fullmatch(r'[\w-]{43}',data['code']):
        raise ValueError('Invalid invitation identity')
    from computer.companion import ACTIONS
    if not isinstance(data['actions'],list) or not data['actions'] or any(a not in ACTIONS for a in data['actions']):
        raise ValueError('Invalid invitation scope')
    return data


def redeem(fields):
    connection=http.client.HTTPSConnection(fields['host'],timeout=5)
    try:
        connection.request('POST','/v1/pair',body=json.dumps(fields).encode(),headers={'Content-Type':'application/json'})
        response=connection.getresponse()
        if response.status!=200:raise ValueError('Pairing refused or expired')
        body=json.loads(response.read(1025))
        token=body.get('credential','')
        if body.get('node')!=fields['node'] or not re.fullmatch(r'[\w-]{43}',token):
            raise ValueError('Invalid pairing response')
        return token
    finally:connection.close()


class OneTimeInvitation:
    def __init__(self,host,config):
        self.fields={'host':host,'node':config['node_id'],'actions':sorted(config['actions']),
                     'code':secrets.token_urlsafe(32)}
        self.claimed=False
        self.deadline=time.monotonic()+300
        self.generation=config['authorization_generation']

    def claim(self,fields,node):
        with node.lock:
            current=json.loads(read_private_text(node.config_path))
            if (not isinstance(fields,dict) or self.claimed or time.monotonic()>=self.deadline or not current.get('managed_credential')
                    or not current.get('enabled') or current.get('stopped')
                    or self.generation!=current['authorization_generation'] or set(fields)!=set(self.fields)
                    or not hmac.compare_digest(fields.get('code',''),self.fields['code'])
                    or fields!=self.fields or sorted(current['actions'])!=self.fields['actions']):
                raise PermissionError('Pairing unavailable')
            self.claimed=True
            return {'node':current['node_id'],'credential':read_private_text(node.directory/'device.key')}


def serve_private(node,server,issue_invitation):
    cli=shutil.which('tailscale')
    if not cli:raise ValueError('Install Tailscale and sign in on both computers first')
    def status(*args):
        return json.loads(subprocess.check_output([cli,*args],timeout=5))
    device=status('status','--json')
    host=device['Self']['DNSName'].rstrip('.').lower()
    if device.get('BackendState')!='Running' or not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.ts\.net',host):
        raise ValueError('A signed-in tailnet with HTTPS is required')
    prior=status('serve','status','--json') or {}
    if prior.get('AllowFunnel') or prior.get('TCP') or prior.get('Web'):
        raise ValueError('Use a dedicated Node tailnet service with no existing Serve or Funnel configuration')
    config=json.loads(read_private_text(node.config_path))
    if not config.get('managed_credential') or not config.get('enabled') or config.get('stopped') or not config.get('actions'):
        raise ValueError('Initialize a managed Node and enable it locally first')
    import threading
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    with subprocess.Popen([cli,'serve','--https=443',f'http://127.0.0.1:{server.server_port}']) as proxy:
        thread.start()
        try:
            if issue_invitation:
                node.invitation=OneTimeInvitation(host,config)
                print('Paste this single-use invitation in the AIBA dashboard within five minutes:',flush=True)
                print(encode(node.invitation.fields),flush=True)
            if proxy.wait()!=0:raise RuntimeError('Tailscale Serve exited unsuccessfully')
        finally:
            if proxy.poll() is None:proxy.terminate()
            server.shutdown()
            thread.join(3)
