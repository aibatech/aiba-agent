"""Bounded local-process adapter for the bundled deterministic reference worker.

No arbitrary shell commands or inherited provider credentials are permitted.
This intentionally does not impersonate a commercial agent integration.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

class ReferenceAdapter:
    def __init__(self, operation, text):
        if operation not in {'copy','uppercase'} or not isinstance(text,str) or len(text)>10000:
            raise ValueError('Invalid reference worker request')
        self.operation=operation; self.text=text; self.pid=None

    def submit(self, assignment, *, idempotency_key, timeout_seconds):
        payload=json.dumps({'operation':self.operation,'text':self.text,'idempotency_key':idempotency_key}).encode('utf-8')
        if len(payload)>65536: raise ValueError('Encoded request exceeds limit')
        environment={k:v for k,v in os.environ.items() if k in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LANG'}}
        worker=Path(__file__).with_name('reference_agent.py')
        with subprocess.Popen([sys.executable,'-I',str(worker)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=environment) as process:
            self.pid=process.pid
            try: output,_=process.communicate(payload,timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                process.kill(); process.communicate(); raise TimeoutError('Reference worker timed out') from None
            if process.returncode: raise RuntimeError('Reference worker failed')
        return output
