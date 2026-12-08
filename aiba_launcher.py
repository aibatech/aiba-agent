from __future__ import annotations
import os
import signal
import subprocess
import sys
import uuid
from pathlib import Path
from config.env import load_env
from updates import UpdateManager
from operations.maintenance import PENDING_CHAT_UPDATE
from updates.chat_maintenance import BOOT_ENV, RECOVERY_EXIT, UPDATE_EXIT


def native_chat_supported(root, args):
    return (
        '--serve' in args
        and Path(os.getenv('AIBA_ROOT', root)).resolve() == root
        and os.getenv('AIBA_CHAT_MAINTENANCE', 'true').lower() in {'1', 'true', 'yes', 'on'}
        and os.getenv('AIBA_CONTAINER_INSTALL') != '1'
        and not any(Path(p).exists() for p in ('/.dockerenv', '/run/.containerenv'))
    )


def main():
    root = Path(__file__).resolve().parent
    load_env(root/'.env')
    manager = UpdateManager(root, Path(os.getenv('AIBA_DATA_DIR', root/'agent_system')))
    marker = manager.data_dir/PENDING_CHAT_UPDATE
    if marker.exists() or marker.is_symlink():
        print('Interrupted chat update requires offline recovery before starting AIBA.', file=sys.stderr)
        return RECOVERY_EXIT
    result = manager.apply_staged()
    if result.get('applied'):
        print(f"Applied AIBA Agent {result['version']} safely. Starting updated version...", flush=True)
    args = sys.argv[1:]
    command = [sys.executable, str(root/'main.py'), *args]
    os.environ.pop(BOOT_ENV, None)  # Never take this process marker from .env.
    if not native_chat_supported(root, args):
        os.execv(sys.executable, command)
    while True:
        boot = uuid.uuid4().hex
        child = subprocess.Popen(command, env={**os.environ, BOOT_ENV: boot})
        stopping = False
        def stop(_signum, _frame):
            nonlocal stopping
            stopping = True
            if child.poll() is None:
                child.terminate()
        previous = signal.signal(signal.SIGTERM, stop)
        try:
            code = child.wait()
        except KeyboardInterrupt:
            stop(None, None)
            return child.wait()
        finally:
            signal.signal(signal.SIGTERM, previous)
        if stopping:
            return code
        if code != UPDATE_EXIT:
            return code
        # Use a fresh interpreter; updates may include a new updater implementation.
        result = subprocess.run([sys.executable, '-m', 'updates.chat_maintenance', boot], cwd=root)
        if result.returncode:
            return result.returncode  # Existing offline recovery remains fail-closed.


if __name__ == '__main__':
    raise SystemExit(main())
