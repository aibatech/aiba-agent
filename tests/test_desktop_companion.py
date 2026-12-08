"""Use a real loopback TLS companion, no physical screen or owner files."""
import base64
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

from agent.loop import AgentLoop
from computer.companion import Companion, CompanionServer, SharedFolder, initialize_pairing, private_bind
from computer.remote_transport import RemoteNodeAuthError, RemoteNodeRequestVerifier, RemoteNodeTransport, sign_request
from diagnostics.capability_state import nodes_state
from tests.test_phase9_loop import make_settings

# One pixel test screenshot; no image or data from this runner's desktop.
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL9hAAAAABJRU5ErkJggg==')


class _Screen:
    def size(self):
        return {'width':1,'height':1}

    def screenshot(self):
        return {'png':base64.b64encode(PNG).decode('ascii')}


class DesktopCompanionTests(unittest.TestCase):
    def setUp(self):
        parent=tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        root=Path(parent.name).resolve()
        self.keys=root/'pair'
        self.share=root/'shared';self.share.mkdir()
        (self.share/'hello.txt').write_text('approved fixture')
        (self.share/'.env').write_text('not a share item')
        (self.share/'credentials').mkdir()
        (self.share/'credentials'/'sample.txt').write_text('not a share item')
        initialize_pairing(self.keys,'127.0.0.1')
        self.token=(self.keys/'token').read_text().strip()
        self.pin=(self.keys/'fingerprint.txt').read_text().strip()
        self.ca=str(self.keys/'cert.pem')
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.ca,self.keys/'key.pem')
        self.service=Companion(self.token,screen=_Screen(),share=SharedFolder(self.share),budget=5)
        self.server=CompanionServer(('127.0.0.1',0),self.service,ctx)
        self.url=f'https://127.0.0.1:{self.server.server_port}'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.settings=make_settings(root/'runtime')

    def test_registry_applies_exact_approval_to_screen_and_files_and_handles_status(self):
        from dataclasses import replace
        settings=replace(self.settings,desktop_enabled=True,require_approval=False)
        policy=json.loads(settings.permissions_path.read_text())
        for key in ('status','list_files','read_file','screenshot','screen_size'):
            entry=policy['tools']['desktop_remote_'+key]
            entry.update(enabled=True,requires_approval=False)  # Attempt to disable this narrow gate.
        settings.permissions_path.write_text(json.dumps(policy))
        config={'AIBA_REMOTE_NODE_URL':self.url,'AIBA_REMOTE_NODE_TOKEN_FILE':str(self.keys/'token'),
                'AIBA_REMOTE_NODE_CERT_SHA256':self.pin,'AIBA_REMOTE_NODE_CA_FILE':self.ca}
        with patch.dict(os.environ,config):
            agent=AgentLoop(settings=settings,interactive=False,start_worker=False)
        self.addCleanup(agent.close)
        self.assertTrue(nodes_state(agent)['remote_companion']['online'])
        self.assertTrue(agent.registry.execute('desktop_remote_status').output['online'])
        self.assertEqual(self.service.used,0)

        def approve(name,args):
            denied=agent.registry.execute(name,args)
            self.assertFalse(denied.ok)
            self.assertFalse(denied.dispatched)
            grant=agent.approvals.action_fingerprint(name,args)
            with agent.approvals.request_scope([grant]):
                result=agent.registry.execute(name,args)
                self.assertTrue(result.ok,result.error)
                self.assertFalse(agent.registry.execute(name,args).ok)
            return result
        listed=approve('desktop_remote_list_files',{})
        self.assertEqual(listed.output['entries'],[{'name':'hello.txt','type':'file'}])
        read=approve('desktop_remote_read_file',{'path':'hello.txt'})
        self.assertEqual(read.output['text'],'approved fixture')
        image=approve('desktop_remote_screenshot',{'path':'sample.png'})
        self.assertTrue(image.verified)
        self.assertEqual((settings.workspace_dir/'sample.png').read_bytes(),PNG)
        self.assertEqual(self.service.used,3)

    def test_remote_browser_read_is_allowlisted_and_requires_exact_registry_approval(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from computer.companion_browser import CompanionBrowser
        from tools.base import ToolResult
        self.service.allow_browser=True
        self.service.browser_reader=CompanionBrowser(['https://example.org'])
        settings=replace(self.settings,desktop_enabled=True,require_approval=False)
        policy=json.loads(settings.permissions_path.read_text())
        name='desktop_remote_browser_read'
        policy['tools'][name]={'enabled':True,'requires_approval':False}
        settings.permissions_path.write_text(json.dumps(policy))
        config={'AIBA_REMOTE_NODE_URL':self.url,'AIBA_REMOTE_NODE_TOKEN_FILE':str(self.keys/'token'),
                'AIBA_REMOTE_NODE_CERT_SHA256':self.pin,'AIBA_REMOTE_NODE_CA_FILE':self.ca,
                'AIBA_REMOTE_NODE_BROWSER_ENABLED':'true','AIBA_REMOTE_NODE_PROFILE':''}
        with patch.dict(os.environ,config):
            agent=AgentLoop(settings=settings,interactive=False,start_worker=False)
        self.addCleanup(agent.close)
        paired=agent.registry.execute
        page='https://example.org/work'
        args={'url':page}
        browser=Mock()
        browser.open.return_value=ToolResult(True,{'url':page})
        browser.state.return_value=ToolResult(True,{'url':page,'title':'Fixture page'})
        browser.page_text.return_value=ToolResult(True,{'text':'Observed remote fixture text'})
        with patch('computer.companion_browser.BrowserSession',return_value=browser) as session:
            self.assertFalse(paired(name,args).dispatched)
            self.assertEqual(self.service.used,0)
            self.assertFalse(paired(name,{'url':'https://example.com/'}).dispatched)
            fingerprint=agent.approvals.action_fingerprint(name,args)
            with agent.approvals.request_scope([fingerprint]):
                result=paired(name,args)
                self.assertFalse(paired(name,args).dispatched)
            self.assertTrue(result.verified,result.error)
            self.assertEqual(result.output['text'],'Observed remote fixture text')
            browser.open.assert_called_once_with(page,timeout_ms=12000)
            browser.close_session.assert_called_once()
            self.assertTrue(session.call_args.kwargs['driver']._read_only)
        live_pin=RemoteNodeTransport(self.url,self.token,self.pin,ca_file=self.ca)
        self.assertFalse(live_pin.call('browser_read',{'url':'https://example.com/'})['ok'])
        with patch('computer.companion_browser.BrowserSession',return_value=browser):
            browser.open.return_value=ToolResult(True,{'url':'https://example.com/redirect'})
            self.assertFalse(live_pin.call('browser_read',{'url':page})['ok'])

    def test_pinned_tls_or_wrong_token_does_not_trigger_work(self):
        with self.assertRaises(RemoteNodeAuthError):
            RemoteNodeTransport(self.url,self.token,'0'*64,ca_file=self.ca).call('screenshot',{})
        with self.assertRaises(RemoteNodeAuthError):
            RemoteNodeTransport(self.url,'B'*48,self.pin,ca_file=self.ca).call('screenshot',{})
        self.assertEqual(self.service.used,0)
        self.assertNotIn(self.token,repr(RemoteNodeTransport(self.url,self.token,self.pin,ca_file=self.ca)))

    def test_writes_non_shared_and_over_budget_actions_denied(self):
        client=RemoteNodeTransport(self.url,self.token,self.pin,ca_file=self.ca)
        for action in ('clipboard_read','type','run','write_file'):
            self.assertIs(client.call(action,{})['ok'],False)
        self.assertEqual(self.service.used,0)
        for name in ('../pair/token', '.env', 'credentials/sample.txt'):
            self.assertIs(client.call('read_file',{'path':name})['ok'],False)
        self.assertTrue(client.call('screen_size',{})['ok'])
        self.assertTrue(client.call('read_file',{'path':'hello.txt'})['ok'])
        self.assertFalse(client.call('screenshot',{})['ok'])
        self.assertEqual(client.call('status',{})['result']['budget']['remaining'],0)

    def test_init_never_replaces_existing_pairing_and_no_public_wildcard_bind(self):
        with self.assertRaises(FileExistsError):
            initialize_pairing(self.keys,'127.0.0.1')
        self.assertEqual((self.keys/'token').read_text().strip(),self.token)
        for host in ('0.0.0.0','8.8.8.8','::','localhost'):
            self.assertFalse(private_bind(host))
        self.assertTrue(private_bind('100.100.100.100'))


class NonceTests(unittest.TestCase):
    def test_reject_nonce_reuse_for_full_signed_window_without_evicting_it(self):
        key='Z'*40
        verifier=RemoteNodeRequestVerifier(key,max_nonces=1)
        def verify(nonce, signed, now):
            sig=sign_request(key,'POST','/v1/action',b'{}',signed,nonce)
            return verifier.verify('POST','/v1/action',b'{}',str(signed),nonce,sig,now=now)
        self.assertTrue(verify('first',1060,1000))
        self.assertFalse(verify('second',1100,1100))
        self.assertFalse(verify('first',1060,1100))
        self.assertTrue(verify('third',1121,1121))
