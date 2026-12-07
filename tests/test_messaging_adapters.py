from __future__ import annotations
import hashlib,hmac,time,unittest
from unittest.mock import patch
from connectors.base import MessagingAdapter
from connectors.discord import DiscordConnector
from connectors.slack import SlackConnector
class Agent:
    def __init__(self):self.calls=[];self.crashes=type("C",(),{"capture":lambda s,e,c:"x"})()
    def handle(self,text,user_id=None,onboard=False):self.calls.append((text,user_id,onboard));return "ok"
class Dummy(MessagingAdapter):
    channel="dummy"
    @classmethod
    def enabled(cls):return False
    def send(self,recipient,text):pass
class MessagingTests(unittest.TestCase):
    def test_duplicate_inbound_event_cannot_repeat_agent_tools_after_restart(self):
        import tempfile
        from pathlib import Path
        from agent.tasks import TaskStore
        with tempfile.TemporaryDirectory() as tmp:
            agent=Agent();agent.tasks=TaskStore(Path(tmp)/'tasks.db');sent=[]
            connector=DiscordConnector(agent,'token',{'7'},lambda *a:sent.append(a) or {})
            event={'t':'MESSAGE_CREATE','d':{'id':'123','author':{'id':'7'},'channel_id':'77','content':'do work'}}
            self.assertTrue(connector.process_event(event))
            agent.tasks=TaskStore(agent.tasks.path)
            self.assertFalse(connector.process_event(event))
            self.assertEqual(len(agent.calls),1);self.assertEqual(len(sent),1)
            from sqlite_utils import connect
            with connect(agent.tasks.path) as db:
                self.assertEqual({r[0] for r in db.execute('SELECT owner FROM tasks')},{'discord:7'})

    def test_delivery_readback_timeout_and_restart_do_not_repeat_post(self):
        import tempfile
        from pathlib import Path
        from agent.tasks import TaskStore
        with tempfile.TemporaryDirectory() as tmp:
            agent=Agent();agent.tasks=TaskStore(Path(tmp)/'tasks.db');posts=[];state={'wrong':False,'timeout':False}
            def transport(method,path,payload=None):
                if method=='POST':posts.append(payload);return {'id':'123','channel_id':'77'}
                if state['timeout']:raise TimeoutError()
                return {'id':'123','channel_id':'77','content':'wrong' if state['wrong'] else 'exact'}
            connector=DiscordConnector(agent,'token',{'7'},transport)
            verified=connector.send('77','exact',operation_id='event-1')[0]
            self.assertTrue(verified.verified)
            agent.tasks=TaskStore(agent.tasks.path)
            self.assertTrue(connector.send('77','exact',operation_id='event-1')[0].verified)
            self.assertEqual(len(posts),1)
            self.assertFalse(connector.send('77','changed',operation_id='event-1')[0].ok)
            state['wrong']=True
            self.assertEqual(connector.send('77','exact',operation_id='event-2')[0].outcome,'failed')
            state['timeout']=True
            result=connector.send('77','exact',operation_id='event-3')[0]
            self.assertEqual(result.outcome,'reported_success');self.assertIsNone(result.verified)
            connector.send('77','exact',operation_id='event-3')
            self.assertEqual(len(posts),3)

    def test_slack_wrong_receipt_and_missing_history_scope_never_verify(self):
        receipt={'ok':True,'channel':'C1','ts':'123.456'}
        connector=SlackConnector(Agent(),'token','secret',{'U1'},lambda p:receipt,
            lambda channel,ts:{'ok':True,'messages':[{'ts':ts,'text':'exact'}]})
        self.assertTrue(connector.send('C1','exact')[0].verified)
        connector.read_transport=lambda *a:{'ok':False,'error':'missing_scope'}
        self.assertIsNone(connector.send('C1','exact')[0].verified)
        receipt['channel']='C2';connector.read_transport=lambda *a:(_ for _ in ()).throw(AssertionError('Must not read wrong channel'))
        self.assertIsNone(connector.send('C1','exact')[0].verified)
    def test_allowlist(self):
        with self.assertRaises(ValueError):Dummy(Agent(),set())
        a=Agent();d=Dummy(a,{"7"});self.assertIsNone(d.handle_text("8","no"));self.assertEqual(d.handle_text("7","hi"),"ok");self.assertEqual(a.calls,[("hi","dummy:7",True)])
    def test_discord(self):
        sent=[];d=DiscordConnector(Agent(),"token",{"7"},lambda m,p,payload=None:sent.append((m,p,payload)) or {})
        self.assertFalse(d.process_event({"t":"MESSAGE_CREATE","d":{"author":{"id":"8"},"channel_id":"c","content":"x"}}));self.assertTrue(d.process_event({"t":"MESSAGE_CREATE","d":{"author":{"id":"7"},"channel_id":"c","content":"hello"}}));self.assertEqual(sent[-1][2]["content"],"ok")
    def test_slack_signature_and_allowlist(self):
        now=1700000000;body=b'{"x":1}';secret="secret";sig="v0="+hmac.new(secret.encode(),b"v0:"+str(now).encode()+b":"+body,hashlib.sha256).hexdigest();sent=[];s=SlackConnector(Agent(),"xoxb",secret,{"U1"},lambda p:sent.append(p) or {"ok":True})
        with patch("time.time",return_value=now):self.assertTrue(s.valid_signature(body,str(now),sig));self.assertFalse(s.valid_signature(body,str(now-600),sig))
        self.assertFalse(s.process_event({"event":{"type":"message","user":"U2","channel":"C","text":"x"}}));self.assertTrue(s.process_event({"event":{"type":"message","user":"U1","channel":"C","text":"hi"}}));self.assertFalse(sent[-1]["mrkdwn"])
if __name__=="__main__":unittest.main()
