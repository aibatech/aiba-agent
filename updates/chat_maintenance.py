"""Private native-launcher handoff for exact owner-approved maintenance."""
import os
import sys
import uuid
from pathlib import Path

from updates.manager import UpdateError, UpdateManager

BOOT_ENV = 'AIBA_CHAT_MAINTENANCE_BOOT'
UPDATE_EXIT = 76
RECOVERY_EXIT = 78
GITHUB_MANIFEST = 'https://github.com/aibatech/aiba-agent/releases/latest/download/update-manifest.json'


def valid_boot(value):
    try:
        return isinstance(value, str) and uuid.UUID(value).hex == value
    except ValueError:
        return False


def chat_updater(root, data_dir, boot):
    if not valid_boot(boot):
        raise ValueError('Invalid launcher instance')
    # Standalone chat never consumes or replaces the CLI/background staging lane.
    return UpdateManager(root, data_dir, staging_dir=Path(data_dir)/'chat-updates'/boot)


class ChatMaintenance:
    def __init__(self, settings, boot, shutdown):
        self.settings = settings
        self.boot = boot
        self.shutdown = shutdown
        self.update_scheduled = False

    def updater(self):
        manager = chat_updater(self.settings.root_dir, self.settings.data_dir, self.boot)
        manager.manifest_url = manager.manifest_url or GITHUB_MANIFEST
        return manager

    def stop_server(self):
        if self.update_scheduled:
            self.shutdown()

    @property
    def exit_code(self):
        return UPDATE_EXIT if self.update_scheduled else 0


def apply_for_launcher(boot):
    root = Path(__file__).resolve().parents[1]
    data = Path(os.getenv('AIBA_DATA_DIR', root/'agent_system'))
    manager = chat_updater(root, data, boot)
    from operations.maintenance import PENDING_CHAT_UPDATE, ProfileLeases
    from security.private_file import write_private_text
    marker = manager.data_dir/PENDING_CHAT_UPDATE
    with ProfileLeases(manager.data_dir, root/'skills'):
        if marker.exists() or marker.is_symlink():
            raise UpdateError('A previous update requires offline recovery')
        write_private_text(marker, boot)
        if not manager._apply_staged(require_newer=True).get('applied'):
            raise UpdateError('No authorized chat update was staged')
        marker.unlink()


if __name__ == '__main__':
    try:
        if len(sys.argv) != 2:
            raise ValueError('Expected launcher instance')
        apply_for_launcher(sys.argv[1])
    except Exception:
        print('Chat upgrade did not complete. Check the local update state and retained backup.', file=sys.stderr)
        sys.exit(RECOVERY_EXIT)
