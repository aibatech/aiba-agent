# Pair a private desktop companion

Use the companion when AIBA runs on one computer but the screen or files are on another. It works over a private IPv4 LAN or a private Tailscale connection. Do not forward the port to the Internet. This companion only observes an explicitly enabled screen and optionally reads a dedicated folder. There is no remote shell, clipboard, process control, clicking, typing, or file writing.

## On the computer with the screen

1. Install AIBA plus its desktop extra in an owner-controlled Python environment: `python -m pip install ".[desktop]"` from the AIBA folder. A file-only companion does not need the desktop extra. On macOS, grant Screen Recording to the application running Python if macOS prompts. Run under your signed-in desktop account.
2. Choose the workstation’s exact reachable private IPv4 address. Run `python -m computer.companion init --config-dir /path/to/new-private-aiba-node --address YOUR_PRIVATE_IP`. The directory must not already exist. AIBA writes one pairing token and a 90-day TLS certificate. It never prints the token. Keep the TLS private key on the workstation.
3. Start this in an owner-run terminal, substituting your paths. Omit `--allow-screen` or `--share` to leave either access off.

   ```sh
   python -m computer.companion serve --bind YOUR_PRIVATE_IP --port 8766 \
     --cert /private/aiba-node/cert.pem --key /private/aiba-node/key.pem \
     --token-file /private/aiba-node/token --allow-screen --share /path/to/dedicated-share
   ```

   Start with one benign UTF-8 test file. Never share your home directory, a whole drive, credential files, or a working folder containing secrets. Folder listing and reads are limited to eligible paths under the share; files must be .txt, .md, .json, .csv or .tsv and at most 128 KiB. Screen capture can include anything visible on that screen. Stop the companion with Ctrl+C to immediately disconnect it.

## On the machine running AIBA

4. Copy the pairing token file securely to an owner-only path **outside** AIBA’s workspace. Also copy the public certificate and verify its SHA-256 fingerprint against the workstation’s `fingerprint.txt` via a trusted channel. Don’t paste token or key values into chat. Set the following values in the owner-managed AIBA environment. The CA file is needed for this self-signed setup.

   ```dotenv
   AIBA_DESKTOP_ENABLED=true
   AIBA_REMOTE_NODE_URL=https://YOUR_PRIVATE_IP:8766
   AIBA_REMOTE_NODE_TOKEN_FILE=/private/path/to/copied-token
   AIBA_REMOTE_NODE_CERT_SHA256=PUBLIC_CERTIFICATE_FINGERPRINT
   AIBA_REMOTE_NODE_CA_FILE=/private/path/to/copied-cert.pem
   ```

5. Back up `config/permissions.json`. Enable `desktop_remote_status` and only the remote read tools you want: `desktop_remote_screen_size`, `desktop_remote_screenshot`, `desktop_remote_list_files`, `desktop_remote_read_file`. Leave `requires_approval` on the four private reads; AIBA requires exact approval for them even if global prompts have been disabled. All ship off by default. The existing `desktop_*` tools without `remote` still target the AIBA host.
6. Restart AIBA. In **Capabilities** or `aiba nodes status`, check that `remote_companion.online` is true. This verifies TLS and authentication; it does not prove screen permissions. Approve one read of the benign test file and one screenshot if enabled, then compare the workspace PNG with what is actually on the workstation. Missing screen permission, a stale certificate, and disabled capabilities are not successes.

To revoke access, stop the companion, remove its owner-managed configuration from AIBA, and rotate the token if it was exposed. To renew a certificate or change addresses, initialize a new private pairing directory and repeat the trusted transfer. Never re-enable a remote action that the workstation owner did not consent to.
