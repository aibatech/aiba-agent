# AIBA update publishing

Set `AIBA_UPDATE_MANIFEST_URL` to an HTTPS JSON document:

```json
{"version":"1.6.2","url":"https://example.com/AIBA-Agent-v1.6.2.zip","sha256":"64 lowercase hexadecimal characters"}
```

AIBA requires HTTPS, validates semantic version syntax, verifies SHA-256, rejects archive traversal and symlinks, and requires the archive `VERSION` to match the manifest. It stages updates under `agent_system/updates`; `aiba_launcher.py` applies a staged update at the next restart and retains the previous source under `agent_system/update-backups`.

## User-facing update prompts

AIBA now defaults to a prompt-first update flow. When the background checker discovers a newer version, Telegram shows **Update** and **Later** buttons. **Update** downloads the release, verifies its checksum and archive safety, and stages it. The staged release is applied by `aiba_launcher.py` on the next restart. AIBA preserves `.env`, `agent_system` data/memory, `.venv`, and `.git` during application and retains the previous source as a rollback backup.

Set `AIBA_AUTO_UPDATE=true` only if you explicitly want unattended staging. The default is `false`. `AIBA_UPDATE_INTERVAL_SECONDS` controls the check interval (default: 86400 seconds / 24 hours).

Container deployments should be updated through the container image lifecycle rather than in-place application.

## Update from GitHub in the standalone web chat

On a native installation started with `aiba_launcher.py --serve` (including the Windows/macOS start scripts), type **`/update`**. By default AIBA checks the latest published [AIBA GitHub release](https://github.com/aibatech/aiba-agent/releases/latest) for its `update-manifest.json` asset. It does not pull branch commits, prereleases, or unsigned archives. Owners with a custom signed release feed can override the default with `AIBA_UPDATE_MANIFEST_URL`.

AIBA asks for one approval for the exact release version and build, downloads and verifies the publisher-signed archive, restarts, and checks that a new ready instance reports the approved version. Memory, chat history and settings stay on the host. The archive checksum is not publisher authentication: the install needs an owner-verified public key in `config/update_publishers.json` and the complete signed manifest described in `updates/publisher.py`. No new trusted release means no installation.

This is an operator control, not a model tool or a Telegram/WhatsApp command. `AIBA_CHAT_MAINTENANCE=false` disables it. A direct API process or a container installation must use its normal service/image manager instead.

If the browser cannot verify the new process, check the host before trying again. If applying an update is interrupted, the launcher will not boot over the private `.aiba-chat-update-pending` marker in the data directory. Follow the offline recovery steps in [the install guide](docs/INSTALL_UPGRADE_RC.md) using the retained code backup. Clear the marker only after the intended code, data and updater state have been verified offline.
