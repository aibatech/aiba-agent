"""Pure name validation plus native Windows handle/race/ACL acceptance."""
import os
from pathlib import Path
import tempfile
import unittest
from tools.windows_paths import validate_windows_path, pinned_parent, open_read, private_file


class WindowsPathNames(unittest.TestCase):
    def test_rejects_ambiguous_device_stream_and_network_names(self):
        self.assertEqual(str(validate_windows_path(r'C:\work\file.txt')),r'C:\work\file.txt')
        for path in (r'C:\work\file:stream',r'C:\work\CON',r'C:\work\NUL.txt',r'C:\work\file.',r'C:\work\file ',r'\\server\share\file',r'file.txt'):
            with self.subTest(path=path),self.assertRaises(PermissionError):validate_windows_path(path)


@unittest.skipUnless(os.name=='nt','Native Windows handles and DACLs')
class NativeWindowsPaths(unittest.TestCase):
    def test_parent_cannot_be_renamed_while_pinned_and_handles_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp)/'parent';parent.mkdir();target=parent/'data.txt';target.write_bytes(b'private')
            with pinned_parent(target):
                with self.assertRaises(OSError):parent.rename(Path(tmp)/'moved')
                fd=open_read(target)
                with os.fdopen(fd,'rb') as stream:self.assertEqual(stream.read(),b'private')
            parent.rename(Path(tmp)/'moved')  # No leaked handle after the operation.

    def test_junction_ancestor_and_hard_linked_reads_fail_closed(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);outside=root/'outside';outside.mkdir();(outside/'data').write_bytes(b'private')
            junction=root/'junction'
            result=subprocess.run(['cmd','/d','/c','mklink','/J',str(junction),str(outside)],capture_output=True,check=False)
            self.assertEqual(result.returncode,0)
            try:
                with self.assertRaises(PermissionError):
                    with pinned_parent(junction/'data'):pass
            finally:junction.rmdir()
            linked=outside/'linked';os.link(outside/'data',linked)
            with pinned_parent(linked),self.assertRaises(PermissionError):open_read(linked)

    def test_secret_temp_file_gets_protected_owner_system_dacl(self):
        import ctypes
        from ctypes import wintypes
        import msvcrt
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'secret.env'
            with path.open('wb') as stream:
                private_file(stream.fileno());stream.write(b'API_KEY=private\n')
                advapi=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32')
                advapi.GetSecurityInfo.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)]
                advapi.GetSecurityInfo.restype=wintypes.DWORD
                descriptor=ctypes.c_void_p()
                self.assertEqual(advapi.GetSecurityInfo(msvcrt.get_osfhandle(stream.fileno()),1,4,None,None,None,None,ctypes.byref(descriptor)),0)
                advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes=[ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(wintypes.LPWSTR),ctypes.POINTER(wintypes.DWORD)]
                advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype=wintypes.BOOL
                kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
                text=wintypes.LPWSTR()
                try:
                    self.assertTrue(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor,1,4,ctypes.byref(text),None))
                    self.assertTrue(text.value.startswith('D:P'))
                    self.assertIn(';;;OW)',text.value);self.assertIn(';;;SY)',text.value)
                    self.assertNotIn(';;;WD)',text.value);self.assertNotIn(';;;BU)',text.value)
                finally:
                    if text:kernel.LocalFree(text)
                    kernel.LocalFree(descriptor)

    def test_diagnostic_append_pins_parent_and_refuses_hardlinked_leaf(self):
        from security.diagnostic_file import diagnostic_stream
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);parent=root/'logs';parent.mkdir();path=parent/'audit.jsonl'
            with diagnostic_stream(path) as stream:
                with self.assertRaises(OSError):parent.rename(root/'moved')
                stream.write('safe\n')
            alias=parent/'alias';os.link(path,alias)
            with self.assertRaises(PermissionError):
                with diagnostic_stream(alias) as stream:stream.write('unsafe')
            self.assertEqual(path.read_text(),'safe\n')
