"""Native Windows parent pinning and no-reparse regular-file reads.

Directory handles omit FILE_SHARE_DELETE for the lifetime of a mutation. Each
ancestor is opened as a reparse point and inspected before traversing further.
This protects path-based leaf operations while ancestors cannot be renamed.
Native contracts: https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-reopenfile
https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-setsecurityinfo
It does not sandbox arbitrary programs launched with the owner's OS account.
"""
from contextlib import contextmanager
import os
from pathlib import Path, PureWindowsPath
from typing import Any


def validate_windows_path(path):
    p=PureWindowsPath(str(path))
    if not p.is_absolute() or not p.drive or p.drive.startswith('\\\\'):
        raise PermissionError('Local absolute Windows drive path required')
    reserved={'CON','PRN','AUX','NUL'}|{f'{kind}{n}' for kind in ('COM','LPT') for n in range(1,10)}
    for part in p.parts[1:]:
        if part in {'.','..'} or part.endswith((' ','.')) or ':' in part or part.split('.')[0].upper() in reserved:
            raise PermissionError('Ambiguous or device Windows path refused')
    return p


def _api() -> tuple[Any,Any,Any]:
    if os.name!='nt': raise OSError('Native Windows filesystem protection unavailable')
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
    class FileInfo(ctypes.Structure):
        _fields_=[('attributes',wintypes.DWORD),('creation',wintypes.FILETIME),('access',wintypes.FILETIME),('write',wintypes.FILETIME),('volume',wintypes.DWORD),('size_high',wintypes.DWORD),('size_low',wintypes.DWORD),('links',wintypes.DWORD),('index_high',wintypes.DWORD),('index_low',wintypes.DWORD)]
    kernel.GetFileInformationByHandle.argtypes=[wintypes.HANDLE,ctypes.POINTER(FileInfo)]
    kernel.GetFileInformationByHandle.restype=wintypes.BOOL
    return ctypes,kernel,FileInfo


def _open(path, *, directory, append=False):
    ctypes,kernel,FileInfo=_api()
    # Attribute-only opens do not participate in Windows share-access checks.
    # Request FILE_LIST_DIRECTORY as well, so omitting SHARE_DELETE pins the name.
    handle=kernel.CreateFileW('\\\\?\\'+str(path),0x81 if directory else (0x80000000 | 0x40000000 if append else 0x80000000),
                              3 if directory else 1,None,4 if append else 3,0x02200000,None)
    if handle==ctypes.c_void_p(-1).value: raise ctypes.WinError(ctypes.get_last_error())
    try:
        info=FileInfo()
        if not kernel.GetFileInformationByHandle(handle,ctypes.byref(info)): raise ctypes.WinError(ctypes.get_last_error())
        if info.attributes & 0x400: raise PermissionError('Windows reparse points refused')
        if bool(info.attributes & 0x10)!=directory: raise PermissionError('Unexpected Windows filesystem entry type')
        if not directory and info.links!=1: raise PermissionError('Hard-linked Windows reads refused')
        return handle
    except BaseException:
        kernel.CloseHandle(handle)
        raise


@contextmanager
def pinned_parent(path: Path, create=False):
    if os.name!='nt':
        yield
        return
    validate_windows_path(path)
    _,kernel,_=_api();handles=[]
    try:
        current=Path(path.anchor)
        handles.append(_open(current,directory=True))
        for part in path.parts[1:-1]:
            current=current/part
            if create:
                try:current.mkdir(mode=0o700)
                except FileExistsError:pass
            handles.append(_open(current,directory=True))
        yield
    finally:
        for handle in reversed(handles):kernel.CloseHandle(handle)


def open_read(path: Path):
    """Caller holds pinned_parent; returned fd owns the checked native handle."""
    import msvcrt
    validate_windows_path(path)
    handle=_open(path,directory=False)
    try:return getattr(msvcrt,'open_osfhandle')(handle,os.O_RDONLY|getattr(os,'O_BINARY'))
    except BaseException:
        _,kernel,_=_api();kernel.CloseHandle(handle)
        raise


def private_file(fd):
    """Set a protected owner/SYSTEM DACL before writing any private bytes."""
    if os.name!='nt':
        os.fchmod(fd,0o600)
        return
    import ctypes
    from ctypes import wintypes
    import msvcrt
    advapi=ctypes.WinDLL('advapi32',use_last_error=True)
    _,kernel,_=_api()
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)]
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype=wintypes.BOOL
    advapi.GetSecurityDescriptorDacl.argtypes=[ctypes.c_void_p,ctypes.POINTER(wintypes.BOOL),ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.BOOL)]
    advapi.GetSecurityDescriptorDacl.restype=wintypes.BOOL
    advapi.SetSecurityInfo.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
    advapi.SetSecurityInfo.restype=wintypes.DWORD
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    kernel.ReOpenFile.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD]
    kernel.ReOpenFile.restype=wintypes.HANDLE
    descriptor=ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(A;;FA;;;OW)(A;;FA;;;SY)',1,ctypes.byref(descriptor),None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        present=wintypes.BOOL();defaulted=wintypes.BOOL();acl=ctypes.c_void_p()
        if not advapi.GetSecurityDescriptorDacl(descriptor,ctypes.byref(present),ctypes.byref(acl),ctypes.byref(defaulted)) or not present:
            raise OSError('Private Windows DACL unavailable')
        security_handle=kernel.ReOpenFile(msvcrt.get_osfhandle(fd),0x60000,3,0)
        if security_handle==ctypes.c_void_p(-1).value: raise ctypes.WinError(ctypes.get_last_error())
        try:
            result=advapi.SetSecurityInfo(security_handle,1,0x80000004,None,None,acl,None)
            if result:raise ctypes.WinError(result)
        finally:kernel.CloseHandle(security_handle)
    finally:kernel.LocalFree(descriptor)


def open_append(path: Path):
    """Open without truncation, reject aliases, and protect before first write.

    Caller retains pinned_parent for the complete append operation. OPEN_ALWAYS
    cannot truncate an existing linked file before handle validation.
    """
    import msvcrt
    validate_windows_path(path)
    handle = _open(path, directory=False, append=True)
    try:
        fd = getattr(msvcrt, 'open_osfhandle')(handle, os.O_RDWR | os.O_APPEND | getattr(os, 'O_BINARY'))
    except BaseException:
        _, kernel, _ = _api(); kernel.CloseHandle(handle)
        raise
    try:
        private_file(fd)
        return fd
    except BaseException:
        os.close(fd)
        raise
