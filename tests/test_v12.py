import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from onboarding.setup import SetupManager
from updates.manager import UpdateError, UpdateManager


def signed_manifest(root,manifest,key=None):
    root=root.resolve()
    import base64
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    from security.private_file import write_private_text
    from updates.publisher import canonical_manifest
    key=key or Ed25519PrivateKey.generate()  # Ephemeral test identity only.
    write_private_text(root/'config/update_publishers.json',json.dumps({'fixture':base64.b64encode(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)).decode()}))
    manifest={**manifest,'commit':'a'*40,'key_id':'fixture'}
    manifest['signature']=base64.b64encode(key.sign(canonical_manifest(manifest))).decode()
    return manifest


class SetupTests(unittest.TestCase):
    def test_secure_configuration_is_generated_once(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            root = Path(tmp)
            manager = SetupManager(root, root / "data")
            first = manager.ensure_configuration()
            token = os.environ["AIBA_API_TOKEN"]
            master = os.environ["AIBA_MASTER_KEY"]
            second = manager.ensure_configuration()
            self.assertEqual(set(first["generated"]), {"AIBA_API_TOKEN", "AIBA_MASTER_KEY"})
            self.assertEqual(second["generated"], [])
            self.assertGreaterEqual(len(token), 48)
            self.assertGreaterEqual(len(master), 48)
            self.assertNotEqual(token, master)
            if os.name != "nt":
                self.assertEqual(root.joinpath(".env").stat().st_mode & 0o777, 0o600)

    def test_setup_completion_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manager = SetupManager(root, root / "data")
            self.assertFalse(manager.status()["complete"])
            manager.complete()
            self.assertTrue(manager.status(provider_count=1)["complete"])


class UpdateTests(unittest.TestCase):
    @staticmethod
    def archive(version="1.2.1", unsafe=False):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("../escape" if unsafe else "aiba/VERSION", version)
            if not unsafe:
                archive.writestr("aiba/marker.txt", "updated")
        return data.getvalue()

    def test_verified_update_stages_and_applies_with_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.0")
            (root / "marker.txt").write_text("old")
            (root / ".env").write_text("SECRET=preserved")
            payload = self.archive()
            manifest = {"version": "1.2.1", "url": "https://example.test/aiba.zip", "sha256": hashlib.sha256(payload).hexdigest()}
            manager = UpdateManager(root, root / "agent_system")
            manifest=signed_manifest(root,manifest)
            with patch("updates.manager._open", return_value=io.BytesIO(payload)):
                self.assertTrue(manager.stage(manifest)["staged"])
            result = manager.apply_staged()
            self.assertTrue(result["applied"])
            self.assertEqual((root / "VERSION").read_text(), "1.2.1")
            self.assertEqual((root / "marker.txt").read_text(), "updated")
            self.assertEqual((root / ".env").read_text(), "SECRET=preserved")
            self.assertEqual((root / "agent_system/update-backups/1.2.0/marker.txt").read_text(), "old")

    def test_unsafe_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.0")
            payload = self.archive(unsafe=True)
            manifest = {"version": "1.2.1", "url": "https://example.test/aiba.zip", "sha256": hashlib.sha256(payload).hexdigest()}
            manager = UpdateManager(root, root / "data")
            manifest=signed_manifest(root,manifest)
            with patch("updates.manager._open", return_value=io.BytesIO(payload)):
                with self.assertRaises(UpdateError):
                    manager.stage(manifest)

    def test_non_https_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"AIBA_UPDATE_MANIFEST_URL": "http://example.test/manifest.json"}):
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.0")
            with self.assertRaises(UpdateError):
                UpdateManager(root, root / "data").check()


if __name__ == "__main__":
    unittest.main()

class ReleaseUpdateRegressionTests(unittest.TestCase):
    def stage(self,root,data,payload=None):
        payload=payload or UpdateTests.archive('1.2.1')
        manifest={'version':'1.2.1','url':'https://example.test/aiba.zip','sha256':hashlib.sha256(payload).hexdigest()}
        manager=UpdateManager(root,data)
        manifest=signed_manifest(root,manifest)
        with patch('updates.manager._open',return_value=io.BytesIO(payload)):manager.stage(manifest)
        return manager

    def test_changed_staged_bytes_and_untrusted_manifest_paths_fail_before_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0');(root/'marker.txt').write_text('old')
            manager=self.stage(root,root/'private-data')
            Path(manager.status()['staged_path']).write_bytes(UpdateTests.archive('1.2.1')+b'changed')
            with self.assertRaises(UpdateError):manager.apply_staged()
            self.assertEqual((root/'marker.txt').read_text(),'old')
            with self.assertRaises(UpdateError):manager.stage({'version':'../../escape','url':'https://example.test/a.zip','sha256':'0'*64})
            self.assertFalse((root.parent/'escape.zip').exists())

    def test_custom_profile_policy_and_full_code_backup_survive_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();data=root/'private-data';data.mkdir()
            (root/'VERSION').write_text('1.2.0');(root/'marker.txt').write_text('old');(root/'unchanged.py').write_text('retained')
            (data/'privacy-erasure.json').write_text('{"owners":["deleted-owner"]}')
            config=root/'config';config.mkdir();(config/'permissions.json').write_text('{"owner_policy":"keep"}')
            payload=io.BytesIO(UpdateTests.archive('1.2.1'))
            with zipfile.ZipFile(payload,'a') as bundle:
                bundle.writestr('aiba/private-data/privacy-erasure.json','{"owners":[]}')
                bundle.writestr('aiba/config/permissions.json','{"owner_policy":"overwrite"}')
                bundle.writestr('aiba/.env','SECRET=replace')
            manager=self.stage(root,data,payload.getvalue());result=manager.apply_staged()
            self.assertEqual((data/'privacy-erasure.json').read_text(),'{"owners":["deleted-owner"]}')
            self.assertEqual((config/'permissions.json').read_text(),'{"owner_policy":"keep"}')
            backup=Path(result['backup']);self.assertEqual((backup/'unchanged.py').read_text(),'retained')
            self.assertFalse((backup/'private-data').exists())
            from operations.maintenance import LOCK_NAME
            self.assertFalse((backup/'skills'/LOCK_NAME).exists())

    def test_failed_replacement_restores_code_and_fences_restart(self):
        from tools import workspace_io
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0');(root/'marker.txt').write_text('old')
            manager=self.stage(root,root/'data');replace=os.replace
            def fail(src,dst,*args,**kwargs):
                live=(Path(dst)==root/'VERSION' or (Path(dst).name=='VERSION' and 'dst_dir_fd' in kwargs and os.path.samestat(os.fstat(kwargs['dst_dir_fd']),root.stat())))
                if live:raise OSError('simulated code commit failure')
                return replace(src,dst,*args,**kwargs)
            with patch.object(workspace_io.os,'replace',side_effect=fail):
                with self.assertRaises(UpdateError):manager.apply_staged()
            self.assertEqual((root/'marker.txt').read_text(),'old');self.assertEqual((root/'VERSION').read_text(),'1.2.0')
            with self.assertRaises(UpdateError):manager.apply_staged()

    def test_redirect_downgrade_and_windows_archive_aliases_are_refused(self):
        from updates.manager import _HTTPSRedirect,version_tuple
        self.assertEqual(version_tuple('1.2.3+build.1'),(1,2,3))
        with self.assertRaises(UpdateError):_HTTPSRedirect().redirect_request(None,None,302,'',{},'http://example.test/archive.zip')
        for name in ('C:/escape','folder\\escape','folder/stream:secret'):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0');archive=root/'bad.zip'
                with zipfile.ZipFile(archive,'w') as bundle:bundle.writestr('VERSION','1.2.1');bundle.writestr(name,'bad')
                if '\\' in name:
                    archive.write_bytes(archive.read_bytes().replace(b'folder/escape',b'folder\\escape'))
                with self.assertRaises(UpdateError):UpdateManager(root,root/'data')._validate_archive(archive)

    def test_active_runtime_blocks_update_replacement(self):
        from operations.maintenance import ProfileLease,MaintenanceBusy
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'VERSION').write_text('1.2.0');(root/'marker.txt').write_text('old')
            data=root/'data';manager=self.stage(root,data)
            with ProfileLease(data,runtime=True):
                with self.assertRaises(MaintenanceBusy):manager.apply_staged()
            self.assertEqual((root/'VERSION').read_text(),'1.2.0')
