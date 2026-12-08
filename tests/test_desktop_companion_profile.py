"""Owner profile and browser probes through the pinned loopback companion."""
from __future__ import annotations

import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

from computer.companion import Companion, CompanionServer, initialize_pairing
from computer.remote_desktop import RemoteDesktop
from computer.remote_transport import RemoteNodeTransport
from security.private_file import read_private_text, write_private_text


class CompanionProfileTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root=Path(temporary.name).resolve()
        self.workspace=root/'workspace'
        self.workspace.mkdir()
        self.pair=root/'node'
        initialize_pairing(self.pair,'127.0.0.1')
        self.profile=self.pair/'connection.json'
        self.token=read_private_text(self.pair/'token').strip()
        self.pin=read_private_text(self.pair/'fingerprint.txt').strip()

    def start(self, app):
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.pair/'cert.pem',self.pair/'key.pem')
        server=CompanionServer(('127.0.0.1',0),app,tls)
        url=f'https://127.0.0.1:{server.server_port}'
        profile=json.loads(read_private_text(self.profile))
        self.assertEqual(profile,{'version':1,'url':'https://127.0.0.1:8766','cert_sha256':self.pin})
        self.assertNotIn(self.token,read_private_text(self.profile))
        profile['url']=url  # Only a test convenience for the dynamically allocated loopback port.
        write_private_text(self.profile,json.dumps(profile))
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return RemoteNodeTransport(url,self.token,self.pin,ca_file=str(self.pair/'cert.pem'))

    def adapter(self, opt_in=False, profile=None):
        with patch.dict(os.environ,{'AIBA_REMOTE_NODE_PROFILE':str(profile or self.profile),
                                    'AIBA_REMOTE_NODE_BROWSER_ENABLED':str(opt_in)},clear=True):
            return RemoteDesktop(lambda name:self.workspace/name)

    def test_browser_only_profile_and_pinned_dispatch(self):
        app=Companion(self.token,allow_browser=True,budget=2)
        client=self.start(app)
        verified={'url':'https://example.com/','status':'verified','startup_verified':True,
                  'content_verified':True,'navigation_verified':True}
        failed={**verified,'content_verified':False,'status':'content_unverified'}
        with patch('diagnostics.browser_readiness.verify_public_browser',side_effect=[verified,failed]) as check:
            denied=self.adapter()
            self.assertTrue(denied.status().output['online'])
            self.assertEqual(denied.status().output['capabilities'],['browser_verify'])
            self.assertFalse(denied.browser_verify().ok)
            self.assertFalse(client.call('browser_verify',{'url':'https://example.org/'})['ok'])
            self.assertFalse(client.call('browser_open',{})['ok'])
            self.assertEqual(app.used,0)
            check.assert_not_called()
            adapter=self.adapter(opt_in=True)
            probe=next(tool for tool in adapter.tools() if tool.name=='desktop_remote_browser_verify')
            result=probe.run()
            self.assertTrue(result.ok,result.error)
            self.assertIs(result.verified,True)
            result=probe.run()
            self.assertFalse(result.ok)
            self.assertEqual(result.output,failed)
            self.assertIs(result.verified,False)
            self.assertFalse(probe.run().ok)
            self.assertEqual(check.call_count,2)
            self.assertEqual(app.used,2)

    def test_node_must_also_opt_in(self):
        app=Companion(self.token,screen=object())
        self.start(app)
        adapter=self.adapter(opt_in=True)
        with patch('diagnostics.browser_readiness.verify_public_browser') as check:
            self.assertFalse(adapter.browser_verify().ok)
            check.assert_not_called()

    def test_malformed_profile_never_falls_back_and_cannot_escape_owner_directory(self):
        good=self.adapter()
        self.assertTrue(good.configured)
        with patch.dict(os.environ,{'AIBA_REMOTE_NODE_PROFILE':str(self.profile),'AIBA_REMOTE_NODE_URL':good.url,
                                    'AIBA_REMOTE_NODE_TOKEN_FILE':good.token_file,'AIBA_REMOTE_NODE_CERT_SHA256':good.fingerprint}):
            data=json.loads(read_private_text(self.profile))
            write_private_text(self.profile,json.dumps({**data,'token_file':'../user-secret'}))
            self.assertFalse(RemoteDesktop(good.resolve).configured)
        for bad in ('http://127.0.0.1:8766','https://8.8.8.8:8766','https://127.0.0.1:8766/path',
                    'https://127.0.0.1:8766#extra','https://user@127.0.0.1:8766'):
            write_private_text(self.profile,json.dumps({**data,'url':bad}))
            self.assertFalse(self.adapter().configured,bad)
        in_workspace=self.workspace/'connection.json'
        write_private_text(in_workspace,json.dumps(data))
        self.assertFalse(self.adapter(profile=in_workspace).configured)
        if os.name=='posix':
            write_private_text(self.profile,json.dumps(data))
            self.profile.chmod(0o644)
            self.assertFalse(self.adapter().configured)
