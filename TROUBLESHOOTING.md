# Troubleshooting

Run `python main.py --doctor` or choose **Run diagnosis** in the dashboard. Each failed check includes a direct remedy.

- `PYTHON_VERSION`: install Python 3.11 or newer.
- `DATA_WRITABLE`: grant the current user write access to `agent_system`.
- `API_TOKEN` / `MASTER_KEY`: rerun the installer or `python setup_cli.py`.
- `DOCKER`: install and start Docker, or use local sandbox mode.
- `DATABASE`: check free disk space and directory permissions.
- `PROVIDER`: reopen setup and connect at least one AI provider or local model server.
- `PORT`: stop the process using port 8765 or change `AIBA_API_PORT`.

Provider connection tests are available beside each provider in the dashboard. API errors include an HTTP status and a concise detail message; background task failures remain available in the job record.

## AIBA reports the browser is enabled, but a page will not open

Native Mac, Windows and Linux installers provision and test the optional browser by default. This installs browser dependencies but does not enable browser tools or change any permissions. To repair an existing install, open the AIBA folder and run the command with AIBA's own Python:

- macOS / Linux: `.venv/bin/python -m scripts.provision_browser`
- Windows PowerShell: `.venv\Scripts\python.exe -m scripts.provision_browser`

The helper verifies actual headless Chromium startup. It can use an installed system Chrome/Chromium binary when Playwright's bundled executable is missing. It always uses an isolated context; it does not attach to your signed-in Chrome profile. If download access or system libraries are missing, the helper reports failure rather than marking the browser ready. On a minimal Linux install, an administrator may need to run `python -m playwright install-deps chromium` in the same Python environment. Core AIBA setup can continue without the optional browser, and `AIBA_INSTALL_SKIP_BROWSER=true` skips provisioning for offline installs.

When enabled, `browser_status` and `aiba --doctor` distinguish a verified launch from a missing dependency. They do not visit a website to check startup. Use `browser_open` on a public URL to verify network access separately. Website mutations, including scrolling, should require approval; to restore the recommended browser policy on an already-customized install, review and back up `config/permissions.json` before running `python scripts/configure_browser.py --enable`. Only enable browser tools if you want them.

To test that the browser can actually use the web, click **Verify browser on a public page** under **Advanced settings → System diagnosis**, or run `python -m scripts.provision_browser --verify-public-page` with AIBA’s Python. The explicit test uses a disposable guarded browser to open only example.com and compare its URL, title and text. The regular startup check remains offline. A failed network or content check is separate from a failed Chromium launch. No login sessions or other websites are tested.
