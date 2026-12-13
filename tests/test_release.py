"""Focused packaging and publisher trust regressions; no production identities."""
import base64
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat,PrivateFormat,NoEncryption
from security.private_file import write_private_text
from updates.manager import UpdateManager,UpdateError,version_key
from updates.publisher import canonical_manifest
from scripts import release
import test_v12 as v12
from test_v12 import signed_manifest


class ReleaseTests(unittest.TestCase):
    def test_invalid_publisher_never_downloads_and_revoked_key_never_applies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0')
            archive=v12.UpdateTests.archive();base={'version':'1.2.1','url':'https://example.test/source.zip','sha256':hashlib.sha256(archive).hexdigest()}
            manager=UpdateManager(root,root/'data');signed=signed_manifest(root,base)
            bad=[base,{**signed,'signature':base64.b64encode(b'0'*64).decode()},
                 {**signed,'commit':'b'*40},{**signed,'url':'https://other.test/source.zip'},
                 {**signed,'version':'1.3.0'},{**signed,'key_id':'unknown'},{**signed,'sha256':'f'*64}]
            for candidate in bad:
                with self.subTest(candidate=list(candidate)),patch('updates.manager._open') as download:
                    with self.assertRaises(UpdateError):manager.stage(candidate)
                    download.assert_not_called()
            with patch('updates.manager._open',return_value=io.BytesIO(archive)):manager.stage(signed)
            write_private_text(root/'config/update_publishers.json','{}')
            with self.assertRaises(UpdateError):manager.apply_staged()
            self.assertEqual((root/'VERSION').read_text(),'1.2.0')

    def test_signed_payload_cannot_rotate_owner_trust_and_state_cannot_drop_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0')
            payload=io.BytesIO(v12.UpdateTests.archive())
            with zipfile.ZipFile(payload,'a') as z:z.writestr('aiba/config/update_publishers.json','{"attacker":"untrusted"}')
            data=payload.getvalue();signed=signed_manifest(root,{'version':'1.2.1','url':'https://example.test/source.zip','sha256':hashlib.sha256(data).hexdigest()})
            trust=(root/'config/update_publishers.json').read_bytes();manager=UpdateManager(root,root/'data')
            with patch('updates.manager._open',return_value=io.BytesIO(data)):manager.stage(signed)
            state=manager.status();del state['publisher_manifest']['signature'];manager._state(state)
            with self.assertRaises(UpdateError):manager.apply_staged()
            state['publisher_manifest']=signed;manager._state(state)
            self.assertTrue(manager.apply_staged()['applied'])
            self.assertEqual((root/'config/update_publishers.json').read_bytes(),trust)

    def test_real_release_manifest_signing_matches_packaged_public_key_and_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();archive=root/'aiba-agent-source.zip';key=Ed25519PrivateKey.generate()
            public=base64.b64encode(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)).decode()
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('aiba-agent/VERSION',release.version())
                z.writestr('aiba-agent/config/update_publishers.json',json.dumps({'fixture':public}))
            pem=key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()).decode()
            with patch.dict(os.environ,{'AIBA_RELEASE_KEY_ID':'fixture','AIBA_RELEASE_SIGNING_KEY':pem}):
                release.manifest(archive,root/'update-manifest.json','https://example.test/source.zip',True)
            manifest=json.loads((root/'update-manifest.json').read_text())
            key.public_key().verify(base64.b64decode(manifest['signature']),canonical_manifest(manifest))
            release.inventory(root)
            hashes=(root/'SHA256SUMS').read_text()
            self.assertIn(release.digest(archive)+'  aiba-agent-source.zip',hashes)
            self.assertIn(release.digest(root/'build-provenance.json')+'  build-provenance.json',hashes)
            with patch.dict(os.environ,{'AIBA_RELEASE_SIGNING_KEY':''}):
                with self.assertRaises(ValueError):release.manifest(archive,root/'blocked.json','https://example.test/source.zip',True)

    def test_packaging_rejects_runtime_data_and_member_traversal(self):
        for name in ('aiba-agent/.env','aiba-agent/agent_system/memory.db','aiba-agent/../escape','wrong/VERSION'):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve();archive=root/'bad.zip'
                with zipfile.ZipFile(archive,'w') as z:
                    z.writestr('aiba-agent/VERSION',release.version());z.writestr(name,'private')
                with self.assertRaises((ValueError,UpdateError)):release.payload(archive,root/'payload')

    def test_tag_prerelease_precedence_does_not_hide_the_stable_upgrade(self):
        self.assertLess(version_key('1.7.0-rc.2'),version_key('1.7.0-rc.10'))
        self.assertLess(version_key('1.7.0-rc.10'),version_key('1.7.0'))
        self.assertEqual(version_key('1.7.0+build.1'),version_key('1.7.0+build.2'))


if __name__=='__main__':unittest.main()


class ReleaseCIScopeTests(unittest.TestCase):
    def test_focused_success_cannot_satisfy_full_release_gate(self):
        focused={'conclusion':'success','displayTitle':'Focused node-privacy checks (not production certification)'}
        failed={'conclusion':'failure','displayTitle':'Production Gate'}
        with self.assertRaises(ValueError):release.require_ci_evidence([focused,failed],full_gate=True)
        release.require_ci_evidence([focused,{'conclusion':'success','displayTitle':'Production Gate'}],full_gate=True)
        release.require_ci_evidence([{'conclusion':'success','displayTitle':'MCP integration'}])
        for records in ([],{'conclusion':'success'},[None]):
            with self.subTest(records=records),self.assertRaises(ValueError):release.require_ci_evidence(records,full_gate=True)
