"""Exception and HTTP error payloads cannot reflect diagnostic credentials."""
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from diagnostics import verify, capability_state


class DiagnosticErrorPrivacyTests(unittest.TestCase):
    def test_telegram_and_http_errors_withhold_urls_and_response_bodies(self):
        marker='private-credential-in-url'
        with patch.object(verify.urllib.request,'urlopen',side_effect=RuntimeError(marker)):
            self.assertNotIn(marker,str(verify._telegram_getme(marker)))
            self.assertNotIn(marker,str(verify._http('GET','/health',marker)))
        error=HTTPError('https://example/'+marker,403,marker,{},io.BytesIO(marker.encode()))
        with patch.object(verify.urllib.request,'urlopen',side_effect=error):
            code,body=verify._http('GET','/health',marker)
            self.assertEqual(code,403);self.assertNotIn(marker,str(body))

    def test_model_provider_withholds_errors_and_refuses_redirects(self):
        from models.provider import ProviderError, _get, _post, _DirectProviderRequest
        from urllib.request import Request
        url='https://provider.example/models'
        self.assertIsNone(_DirectProviderRequest().redirect_request(
            Request(url),None,302,'',{},'https://other.example/'))
        for call in (lambda: _get(url,{}),lambda: _post(url,{},{})):
            body=io.BytesIO(b'private-response')
            err=HTTPError(url,403,'private-reason',{},body)
            with patch('urllib.request.OpenerDirector.open',side_effect=err):
                with self.assertRaises(ProviderError) as caught:call()
            self.assertEqual(str(caught.exception),'Provider returned HTTP 403')
            self.assertTrue(body.closed)

    def test_status_errors_do_not_reflect_untrusted_exception_messages(self):
        class Failed:
            def status(self):raise RuntimeError('private-credential-in-exception')
        loop=SimpleNamespace(computer_node=Failed(),subagents=Failed())
        self.assertNotIn('private-credential',str(capability_state.nodes_state(loop)))
        self.assertNotIn('private-credential',str(capability_state.subagents_state(loop)))

    def test_hard_link_alias_cannot_copy_secret_or_read_host_credentials(self):
        import os
        import tempfile
        from pathlib import Path
        from tools.host_files import HostFiles
        from tools.secret_admin import SecretAdmin
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.env';source.write_text('API_KEY=private\n')
            alias=Path(tmp)/'innocent.txt';os.link(source,alias)
            self.assertFalse(HostFiles().read(str(alias)).ok)
            self.assertFalse(SecretAdmin().copy_env_secret(str(alias),str(Path(tmp)/'dest.env'),'API_KEY').ok)
            self.assertFalse((Path(tmp)/'dest.env').exists())
