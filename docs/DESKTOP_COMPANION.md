# Pair a private desktop companion

Use the companion when AIBA runs on one computer but the device, shared files, or browser environment are on another. Connect over a private IPv4 LAN or Tailscale. Do not forward the port to the Internet. The companion does not have remote shell, clipboard, process control, clicking, typing, or file writing. Screen, shared files and the fixed browser check are independent opt-ins.

## On the computer you want to pair

1. Install AIBA in an owner-controlled Python environment. For screen capture, install `python -m pip install ".[desktop]"` from the AIBA folder, run the companion under your signed-in desktop account, and grant Screen Recording if macOS prompts. Folder-only access does not need the desktop extra.
2. Choose the computer’s exact reachable private IPv4 address. Run:

   ```sh
   python -m computer.companion init --config-dir /private/aiba-node --address YOUR_PRIVATE_IP
   ```

   Use a new directory. This creates a pairing token, a private TLS key, a 90-day certificate, its fingerprint, and a `connection.json` profile that records the address and fingerprint. It never prints or embeds the token in the profile. If using a port other than 8766, supply the same `--port` to both `init` and `serve`.
3. Start the companion under your account. Include only the capabilities you want, using at least one of `--allow-screen`, `--share`, or `--allow-browser`.

   ```sh
   python -m computer.companion serve --bind YOUR_PRIVATE_IP --port 8766 \
     --cert /private/aiba-node/cert.pem --key /private/aiba-node/key.pem \
     --token-file /private/aiba-node/token --allow-screen --share /path/to/dedicated-share
   ```

   Start with one benign UTF-8 test file. Never share your home directory, a whole drive, or a folder containing secrets. Folder reads are limited to eligible paths under the share; files must be .txt, .md, .json, .csv or .tsv and at most 128 KiB. Screenshots can include anything visible. Stop the companion with Ctrl+C to disconnect it.

## On the machine running AIBA

4. Transfer **only** `connection.json`, `cert.pem`, and `token` securely into the same new, owner-only directory **outside** AIBA’s workspace. Keep the filenames. On Unix, set the directory to mode 700 and all three files to 600, owned by the user running AIBA. Verify that the profile’s fingerprint matches the workstation’s `fingerprint.txt` over a trusted channel. Never copy the TLS private key or paste credentials into chat. Set these values in the owner-managed AIBA environment:

   ```dotenv
   AIBA_DESKTOP_ENABLED=true
   AIBA_REMOTE_NODE_PROFILE=/private/path/to/connection.json
   ```

   Existing installs can keep the individual `AIBA_REMOTE_NODE_URL`, `AIBA_REMOTE_NODE_TOKEN_FILE`, `AIBA_REMOTE_NODE_CERT_SHA256`, and `AIBA_REMOTE_NODE_CA_FILE` values. A supplied profile always takes precedence; if it is unreadable or invalid, AIBA does not fall back to those values.
5. Back up `config/permissions.json`. Enable `desktop_remote_status` and only the remote read tools you want: `desktop_remote_screen_size`, `desktop_remote_screenshot`, `desktop_remote_list_files`, and `desktop_remote_read_file`. Leave approval on for private reads. They require exact approval even when global prompts are disabled. The existing `desktop_*` tools without `remote` still target the machine running AIBA.
6. Restart AIBA. In **Capabilities** or `aiba nodes status`, verify that `remote_companion.online` is true. That proves TLS and token authentication, not screen permissions. Approve one read of the benign test file and one screenshot if enabled, then compare the workspace PNG with the paired computer’s screen.

## Verify the paired computer’s browser

On the paired computer, run `python -m scripts.provision_browser` in the same AIBA Python environment. Add `--allow-browser` to the companion’s `serve` command. On the AIBA host, set `AIBA_REMOTE_NODE_BROWSER_ENABLED=true`, enable `desktop_remote_browser_verify` with `requires_approval` on, and restart AIBA. Then ask AIBA to verify the **paired computer’s** browser and approve that exact action.

The check uses a fresh, guarded Chromium session, opens only the fixed public test URL `https://example.com/`, verifies the expected title and text, and closes the session. It does not read the paired computer’s existing tabs, sign in, accept a custom URL, or operate on private accounts. A paired node may be online even if Chromium is missing or failed to launch. AIBA reports startup, navigation, and content verification separately; a failed check is not treated as browser readiness.

## Read another approved public website on the paired computer

To permit public HTML reads, add `--browser-origin https://example.org` to the companion's `serve` command alongside `--allow-browser`. Repeat for up to five exact HTTPS origins. On the AIBA host, also enable `desktop_remote_browser_read` with exact approval. Ask AIBA to read a specific public page on the paired computer. Each read creates a disposable session, limits DNS and final navigation to those origins, disables scripts and downloads, and returns a bounded title/text readback. It will not read existing signed-in profiles, submit forms, click, or allow query strings, credentials or fragments. An approved origin does not imply permission to use other linked sites.

To revoke access, stop the companion, remove its owner-managed AIBA configuration, and rotate the token if it was exposed. To renew a certificate or change address, initialize a new private pairing directory and repeat the trusted transfer.
