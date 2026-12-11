"""Bounded cooperative local command execution for the owner-authorized Node.

Process groups/Windows jobs cancel owned work; they do not sandbox an OS account.
Windows uses the documented inherited handle list and AssignProcessToJobObject:
https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects
https://docs.python.org/3/library/subprocess.html#subprocess.STARTUPINFO
"""
from __future__ import annotations
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

from tools.base import ToolResult
from tools.windows_paths import private_file

# The trusted launcher joins the job before accepting any owner command. -I
# excludes workspace/PYTHONPATH startup code. No command or credential in argv.
_LAUNCHER='''import json,os,subprocess,sys
if os.name=='nt':
 import ctypes
 from ctypes import wintypes
 k=ctypes.WinDLL('kernel32',use_last_error=True)
 k.GetCurrentProcess.restype=wintypes.HANDLE
 k.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
 k.AssignProcessToJobObject.restype=wintypes.BOOL
 k.CloseHandle.argtypes=[wintypes.HANDLE]
 handle=int(sys.argv[1])
 if not k.AssignProcessToJobObject(handle,k.GetCurrentProcess()):raise ctypes.WinError(ctypes.get_last_error())
 k.CloseHandle(handle)
sys.stdout.buffer.write(b'AIBA_NODE_READY\\n');sys.stdout.buffer.flush()
payload=json.loads(sys.stdin.buffer.readline(262145))
child=subprocess.Popen(payload,stdin=subprocess.DEVNULL)
raise SystemExit(child.wait())
'''
_READY=b'AIBA_NODE_READY\n'


class WindowsJob:
    """No breakaway grant; kill every associated process on last handle close."""
    kernel: Any
    handle: Any
    def __init__(self):
        if os.name!='nt':raise OSError("Windows Job Objects require Windows")
        import ctypes
        from ctypes import wintypes
        self.ctypes=ctypes;self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        class Basic(ctypes.Structure):
            _fields_=[('process_time',ctypes.c_int64),('job_time',ctypes.c_int64),
                ('flags',wintypes.DWORD),('min_working',ctypes.c_size_t),('max_working',ctypes.c_size_t),
                ('active_limit',wintypes.DWORD),('affinity',ctypes.c_size_t),
                ('priority',wintypes.DWORD),('scheduling',wintypes.DWORD)]
        class Counters(ctypes.Structure):
            _fields_=[(name,ctypes.c_uint64) for name in ('reads','writes','others','read_bytes','write_bytes','other_bytes')]
        class Extended(ctypes.Structure):
            _fields_=[('basic',Basic),('io',Counters),('process_memory',ctypes.c_size_t),
                ('job_memory',ctypes.c_size_t),('peak_process',ctypes.c_size_t),('peak_job',ctypes.c_size_t)]
        kernel=self.kernel
        kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR];kernel.CreateJobObjectW.restype=wintypes.HANDLE
        kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
        kernel.SetInformationJobObject.restype=wintypes.BOOL
        kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
        self.handle=kernel.CreateJobObjectW(None,None)
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        info=Extended();info.basic.flags=0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(self.handle,9,ctypes.byref(info),ctypes.sizeof(info)):
            self.close();raise ctypes.WinError(ctypes.get_last_error())
    def close(self):
        if self.handle:self.kernel.CloseHandle(self.handle);self.handle=None


def run_local(argv,workspace,timeout,environment,probe,*,max_output=1024*1024):
    """Probe cancellation while running; interrupted effects remain unknown."""
    job=None;process=None;reason=None
    deadline=time.monotonic()+timeout
    with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as errors:
        try:
            private_file(output.fileno());private_file(errors.fileno())
            startup=None;launcher=[sys.executable,'-I','-c',_LAUNCHER]
            if os.name=='nt':
                job=WindowsJob()
                getattr(os,"set_handle_inheritable")(job.handle,True)
                startup=subprocess.STARTUPINFO();startup.lpAttributeList={'handle_list':[job.handle]}
                launcher.append(str(job.handle))
            try:
                process=subprocess.Popen(launcher,stdin=subprocess.PIPE,stdout=output,stderr=errors,
                    cwd=workspace,env=environment,start_new_session=os.name!='nt',startupinfo=startup,close_fds=True)
            finally:
                if job:getattr(os,"set_handle_inheritable")(job.handle,False)
            # No untrusted command starts until job/group setup and owner authority
            # have been checked. Read readiness through a private bounded file.
            while True:
                if not probe():reason='cancelled';break
                if time.monotonic()>=deadline:reason='timeout';break
                if os.fstat(output.fileno()).st_size>=len(_READY):
                    output.seek(0)
                    if output.read(len(_READY))!=_READY:reason='launcher_refused';break
                    assert process.stdin is not None
                    process.stdin.write(json.dumps(argv).encode()+b'\n');process.stdin.close()
                    break
                if process.poll() is not None:reason='launcher_refused';break
                time.sleep(.05)
            while reason is None and process.poll() is None:
                if not probe():reason='cancelled';break
                if time.monotonic()>=deadline:reason='timeout';break
                if os.fstat(output.fileno()).st_size+os.fstat(errors.fileno()).st_size>max_output:
                    reason='output_limit';break
                time.sleep(.05)
            if reason is None and os.fstat(output.fileno()).st_size+os.fstat(errors.fileno()).st_size>max_output:
                reason='output_limit'
        except Exception:reason='execution_interrupted'
        finally:
            # A Windows job owns descendants through close. On POSIX, only signal
            # an unreaped leader: its reserved PID prevents process-group reuse.
            if job:job.close()
            elif process is not None and process.returncode is None:
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            if process is not None:
                try:process.wait(timeout=2)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=2)
        if reason:
            return ToolResult(False,error='Local command '+reason+'; inspect effects before retry',dispatched=True,
                              evidence={'scope':'owned_process_interruption','reason':reason})
        if process is None:return ToolResult(False,error='Local process unavailable',dispatched=True)
        output.seek(max(len(_READY),os.fstat(output.fileno()).st_size-12000))
        errors.seek(max(0,os.fstat(errors.fileno()).st_size-12000))
        return ToolResult(process.returncode==0,{'returncode':process.returncode,
            'stdout':output.read(12000).decode('utf-8','replace'),'stderr':errors.read(12000).decode('utf-8','replace')},
            error=None if process.returncode==0 else 'Command failed',dispatched=True,verified=False if process.returncode else None,
            evidence={'scope':'process_exit_only'})
