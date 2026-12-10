"""Standalone maintenance approval and signed staging regressions."""
import base64
import hashlib
import io
import json
import tempfile
import unittest
import uuid
from urllib.error import HTTPError
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from agent.enhanced_loop import AgentLoop
from api.server import create_app
from operations.maintenance import MaintenanceBusy, PENDING_CHAT_UPDATE, ProfileLease
from tests.test_phase9_loop import make_settings
from tests import test_v12
from updates.chat_maintenance import ChatMaintenance, GITHUB_MANIFEST, UPDATE_EXIT
from updates.publisher import canonical_manifest
from security.private_file import write_private_text



class ChatMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root/'VERSION').write_text('1.2.0')
        self.agent = AgentLoop(settings=make_settings(self.root), interactive=False, start_worker=False)
        self.addCleanup(self.agent.close)
        self.app = create_app(self.agent)
        self.client = TestClient(self.app)
        self.headers = {'Authorization': 'Bearer '+self.agent.settings.api_token}
        self.shutdowns = []
        self.runtime = ChatMaintenance(self.agent.settings, uuid.uuid4().hex, lambda: self.shutdowns.append(True))
        self.app.state.chat_maintenance = self.runtime

    def post(self, room='owner-room', token=None, *, authenticate=True, **fields):
        return self.client.post('/v1/customer/maintenance',
            json={'conversation_id': room, **fields,
                  **({'approved_tools': [token]} if token is not None else {})},
            headers=self.headers if authenticate else {})

    def token(self):
        result = self.post()
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['status'], 'approval_required')
        return result.json()['approval_required'][0]['approval_token']

    def test_only_native_owner_can_update(self):
        self.assertEqual(self.post(authenticate=False).status_code, 401)
        self.assertEqual(self.post(command='arbitrary').status_code, 422)
        self.assertEqual(self.post(action='factory_reset').status_code, 422)
        self.assertEqual(self.shutdowns, [])

    def test_missing_launcher_and_chat_model_interception(self):
        self.app.state.chat_maintenance = None
        self.assertEqual(self.post().status_code, 409)
        with patch.object(self.agent, 'handle_result') as model:
            result = self.client.post('/v1/customer/chat', headers=self.headers,
                                       json={'instruction': '/update', 'conversation_id': 'owner-room'})
        self.assertEqual(result.json()['status'], 'complete')
        model.assert_not_called()

    def test_signed_update_binds_release_and_stages_only_after_click(self):
        payload = test_v12.UpdateTests.archive()
        key = Ed25519PrivateKey.generate()
        trust = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        write_private_text(self.root/'config/update_publishers.json',json.dumps({'fixture':trust}))
        def signed(url):
            body = {'version':'1.2.1','url':url,'sha256':hashlib.sha256(payload).hexdigest(),
                    'commit':'a'*40,'key_id':'fixture'}
            return {**body,'signature':base64.b64encode(key.sign(canonical_manifest(body))).decode()}
        manifest = signed('https://example.test/archive')
        replacement = signed('https://example.test/changed')
        legacy = self.agent.updates
        legacy._state({'sentinel': True})
        downloads = []
        def open_(url, timeout):
            if url == 'https://example.test/feed':
                return io.BytesIO(json.dumps(feed).encode())
            downloads.append(url)
            return io.BytesIO(payload)
        feed = manifest
        with patch.dict('os.environ', {'AIBA_UPDATE_MANIFEST_URL': 'https://example.test/feed'}), patch('updates.manager._open', side_effect=open_):
            token = self.token()
            self.assertEqual(downloads, [])
            self.assertEqual(self.post(room='different',token=token).status_code,409)
            first_boot=self.runtime.boot
            self.runtime.boot=uuid.uuid4().hex
            self.assertEqual(self.post(token=token).status_code,409)
            self.runtime.boot=first_boot
            feed = replacement
            self.assertEqual(self.post(token=token).status_code, 409)
            self.assertEqual(downloads, [])
            feed = manifest
            result = self.post(token=token)
            self.assertEqual(result.json()['expected_version'], '1.2.1')
            self.assertEqual(self.post(token=token).status_code,409)
        self.assertEqual(downloads, [manifest['url']])
        self.assertEqual(self.runtime.exit_code, UPDATE_EXIT)
        self.assertEqual(self.shutdowns, [True])
        self.assertEqual(self.runtime.updater().status()['staged_version'], '1.2.1')
        self.assertTrue(legacy.status()['sentinel'])
        self.assertEqual(legacy.current_version, '1.2.0')
        self.agent.close()
        self.assertTrue(self.runtime.updater().apply_staged(require_newer=True)['applied'])
        self.assertEqual(legacy.current_version, '1.2.1')

    def test_github_default_and_failed_release_do_not_restart(self):
        missing=HTTPError(GITHUB_MANIFEST,404,'Not Found',{},None)
        with patch.dict('os.environ', {'AIBA_UPDATE_MANIFEST_URL': ''}), patch('updates.manager._open',side_effect=missing) as lookup:
            self.assertIn('No signed update', self.post().json()['result'])
            lookup.assert_called_once_with(GITHUB_MANIFEST,timeout=20)
        with patch.dict('os.environ', {'AIBA_UPDATE_MANIFEST_URL': 'https://example.test/feed'}), patch(
                'updates.manager._open', return_value=io.BytesIO(b'invalid')):
            self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.shutdowns, [])
        self.assertFalse(self.runtime.update_scheduled)

    def test_update_marker_blocks_runtime_until_recovered(self):
        self.agent.close()
        (self.agent.settings.data_dir/PENDING_CHAT_UPDATE).touch()
        with self.assertRaises(MaintenanceBusy):
            ProfileLease(self.agent.settings.data_dir, runtime=True)
