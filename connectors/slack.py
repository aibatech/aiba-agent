from __future__ import annotations
import hashlib,hmac,json,os,time,urllib.parse,urllib.request
from connectors.base import MessagingAdapter,deliver_once,claim_inbound

def _ids(raw:str)->set[str]:return {x.strip() for x in raw.split(",") if x.strip()}

class SlackConnector(MessagingAdapter):
    channel="slack"
    def __init__(self,agent,bot_token=None,signing_secret=None,allowed_users=None,transport=None,read_transport=None):
        self.bot_token=(bot_token or os.getenv("AIBA_SLACK_BOT_TOKEN","")).strip();self.signing_secret=(signing_secret or os.getenv("AIBA_SLACK_SIGNING_SECRET","")).strip()
        if not self.bot_token or not self.signing_secret:raise ValueError("Slack bot token and signing secret are required")
        super().__init__(agent,allowed_users if allowed_users is not None else _ids(os.getenv("AIBA_SLACK_ALLOWED_USERS","")))
        self.transport=transport or self._request
        self.read_transport=read_transport or self._read_message
    @classmethod
    def enabled(cls):return os.getenv("AIBA_SLACK_ENABLED","false").lower() in {"1","true","yes","on"}
    def valid_signature(self,body:bytes,timestamp:str,signature:str)->bool:
        try:ts=int(timestamp)
        except Exception:return False
        if abs(int(time.time())-ts)>300:return False
        base=b"v0:"+str(ts).encode()+b":"+body
        expected="v0="+hmac.new(self.signing_secret.encode(),base,hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected,signature or "")
    def _request(self,payload):
        req=urllib.request.Request("https://slack.com/api/chat.postMessage",data=json.dumps(payload).encode(),headers={"Authorization":f"Bearer {self.bot_token}","Content-Type":"application/json; charset=utf-8"})
        with urllib.request.urlopen(req,timeout=30) as response:
            data=json.loads(response.read().decode())
        if not data.get("ok"):raise RuntimeError("Slack API rejected message")
        return data
    def _read_message(self,channel,ts):
        query=urllib.parse.urlencode({'channel':channel,'latest':ts,'inclusive':'true','limit':1})
        request=urllib.request.Request('https://slack.com/api/conversations.history?'+query,headers={'Authorization':f'Bearer {self.bot_token}'})
        from models.provider import _request_json
        return _request_json(request,30)
    def send(self,recipient,text,*,operation_id=None,principal=None):
        import re
        results=[]
        for i in range(0,len(str(text)),3500):
            payload={"channel":recipient,"text":str(text)[i:i+3500],"mrkdwn":False}
            def verify(receipt):
                ts=receipt.get('ts')
                if receipt.get('ok') is False:return False
                if receipt.get('ok') is not True or receipt.get('channel')!=recipient or not isinstance(ts,str) or not re.fullmatch(r'\d+\.\d+',ts):return None
                record=self.read_transport(recipient,ts)
                if record.get('ok') is not True:return None
                return any(m.get('ts')==ts and m.get('text')==payload['text'] for m in record.get('messages',[]))
            results.append(deliver_once(self.agent,'slack',recipient,payload,self.transport,verify,
                           operation_id=f'{operation_id}:{i}' if operation_id is not None else None,principal=principal))
        return results
    def process_event(self,event:dict)->bool:
        if event.get("type")=="url_verification":return False
        e=event.get("event") or {}
        if e.get("type")!="message" or e.get("subtype") or e.get("bot_id"):return False
        principal=str(e.get("user") or "");channel=str(e.get("channel") or "");text=str(e.get("text") or "")
        if not channel or not self.authorized(principal):return False
        if not claim_inbound(self.agent,'slack',principal,event.get('event_id')):return False
        try:answer=self.handle_text(principal,text)
        except Exception as exc:
            crash=self.agent.crashes.capture(exc,{"connector":"slack"});answer=f"AIBA could not complete that request. Crash ID: {crash}"
        if answer:self.send(channel,answer,operation_id=event.get('event_id'),principal=principal)
        return bool(answer)
