"""Authenticated remote computer-node control transport.

This module supplies a narrow HTTPS JSON transport. The AIBA server signs each
request with an HMAC node token; the remote node verifies timestamp, nonce and
signature before dispatch. TLS certificate verification is mandatory and may be
pinned to an operator-provided SHA-256 certificate fingerprint. This transport
is disabled unless explicitly configured by the operator.
"""
from __future__ import annotations
import hashlib,hmac,json,secrets,ssl,time,http.client
from urllib.parse import urlsplit
from dataclasses import dataclass

class RemoteNodeAuthError(PermissionError):pass

def sign_request(token:str,method:str,path:str,body:bytes,timestamp:int,nonce:str)->str:
    digest=hashlib.sha256(body).hexdigest()
    canonical=f"{timestamp}\n{nonce}\n{method.upper()}\n{path}\n{digest}".encode()
    return hmac.new(token.encode(),canonical,hashlib.sha256).hexdigest()

def verify_request(token:str,method:str,path:str,body:bytes,timestamp:int,nonce:str,signature:str,now:int|None=None,max_skew:int=60)->bool:
    current=int(time.time() if now is None else now)
    if abs(current-int(timestamp))>max_skew:return False
    expected=sign_request(token,method,path,body,int(timestamp),nonce)
    return hmac.compare_digest(expected,signature or "")


class RemoteNodeRequestVerifier:
    """Server-side signed-request verifier with bounded nonce replay cache."""
    def __init__(self,token:str,max_skew:int=60,max_nonces:int=4096):
        if len(token)<32: raise ValueError("remote computer node token is too short")
        self.token=token;self.max_skew=int(max_skew);self.max_nonces=int(max_nonces);self._seen={};self._lock=__import__("threading").Lock()
        if self.max_skew<0 or self.max_nonces<1:raise ValueError("invalid replay cache bounds")
    def verify(self,method:str,path:str,body:bytes,timestamp:str,nonce:str,signature:str,now:int|None=None)->bool:
        try: ts=int(timestamp)
        except (TypeError,ValueError): return False
        current=int(time.time() if now is None else now)
        if not nonce or len(nonce)>256 or not verify_request(self.token,method,path,body,ts,nonce,signature,now=current,max_skew=self.max_skew): return False
        with self._lock:
            self._seen={n:expiry for n,expiry in self._seen.items() if expiry>=current}
            if nonce in self._seen:return False
            if len(self._seen)>=self.max_nonces:
                return False  # Never evict a nonce while its signature remains valid.
            self._seen[nonce]=ts+self.max_skew
        return True

@dataclass
class RemoteNodeTransport:
    base_url:str
    token:str
    cert_sha256:str=""
    timeout_s:float=20
    allow_loopback:bool=False
    node_id:str=""
    def __post_init__(self):
        url=urlsplit(self.base_url)
        local_http=self.allow_loopback and url.scheme=="http" and url.hostname in ("127.0.0.1","::1")
        if ((url.scheme!="https" and not local_http) or not url.hostname or url.username is not None
                or url.password is not None or url.query or url.fragment or url.path not in ("","/")):
            raise ValueError("remote computer node requires an https origin")
        self._host=url.hostname;self._port=url.port or (80 if local_http else 443)
        self._local_http=local_http
        if len(self.token)<32:raise ValueError("remote computer node token is too short")
        pin=self.cert_sha256.lower().replace(":","")
        if pin and (len(pin)!=64 or any(c not in "0123456789abcdef" for c in pin)):
            raise ValueError("invalid remote node certificate fingerprint")
        if local_http and pin:raise ValueError("TLS pin requires https")
        self.cert_sha256=pin
        if not isinstance(self.node_id,str) or not self.node_id.strip() or len(self.node_id)>128:
            raise ValueError("expected remote Node identity is required")
        if not 0<float(self.timeout_s)<=120:raise ValueError("invalid remote node timeout")
    def call(self,action:str,arguments:dict,*,operation_id:str|None=None,requirements:dict|None=None)->dict:
        # Callers retain the operation identity across lost acknowledgments.
        operation_id=operation_id or secrets.token_urlsafe(24)
        path="/v1/action"
        request={"node_id":self.node_id,"operation_id":operation_id,"action":action,"arguments":arguments}
        if requirements:request['requirements']=requirements
        body=json.dumps(request,separators=(",",":")).encode()
        ts=int(time.time()); nonce=secrets.token_urlsafe(18); sig=sign_request(self.token,"POST",path,body,ts,nonce)
        connection=(http.client.HTTPConnection(self._host,self._port,timeout=self.timeout_s) if self._local_http else
                    http.client.HTTPSConnection(self._host,self._port,timeout=self.timeout_s,context=ssl.create_default_context()))
        try:
            # Complete ordinary CA/hostname validation and optional pin validation
            # before exposing the signed action or its arguments to the peer.
            connection.connect()
            if self.cert_sha256:
                cert=getattr(connection.sock,"getpeercert")(binary_form=True) if connection.sock else None
                actual=hashlib.sha256(cert or b"").hexdigest()
                if not cert or not hmac.compare_digest(actual,self.cert_sha256):
                    raise RemoteNodeAuthError("remote node TLS certificate pin mismatch")
            connection.request("POST",path,body=body,headers={
                "Content-Type":"application/json","Accept-Encoding":"identity",
                "X-AIBA-Timestamp":str(ts),"X-AIBA-Nonce":nonce,"X-AIBA-Signature":sig})
            response=connection.getresponse()
            if response.status!=200:
                raise RemoteNodeAuthError("remote node refused action; outcome requires reconciliation")
            if response.getheader("Content-Encoding","identity").lower()!="identity":
                raise RemoteNodeAuthError("unsupported remote node response encoding")
            data=response.read(1024*1024+1)
            if len(data)>1024*1024:raise RemoteNodeAuthError("remote node response exceeds limit")
            result=json.loads(data.decode("utf-8"))
            if not isinstance(result,dict):raise RemoteNodeAuthError("invalid remote node response")
            if result.get("operation_id")!=operation_id or (self.node_id and result.get("node_id")!=self.node_id):
                raise RemoteNodeAuthError("remote node operation identity mismatch")
            return result
        finally:
            connection.close()
