"""Provision and verify optional Chromium in this AIBA Python environment."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from tools.browser_session import BrowserSession

ROOT = Path(__file__).resolve().parents[1]


def probe() -> dict:
    session = BrowserSession(enabled=True)
    try:
        return session.node_status().output
    finally:
        session.close_session()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify startup only; no installs or external navigation')
    parser.add_argument('--verify-public-page', action='store_true',
                        help='read one fixed public HTTPS page with an isolated browser; no installation')
    options = parser.parse_args(argv)
    if options.verify_public_page:
        from diagnostics.browser_readiness import verify_public_browser
        evidence=verify_public_browser()
        print(json.dumps(evidence,indent=2))
        return 0 if evidence['content_verified'] else 1
    status = probe()
    if not status['session_open'] and not options.check:
        try:
            if status['status'] == 'playwright_missing':
                subprocess.run([sys.executable, '-m', 'pip', 'install', '.[browser]'],
                               cwd=ROOT, check=True, timeout=600)
            if status['status'] in {'playwright_missing', 'chromium_missing'}:
                subprocess.run([sys.executable, '-m', 'playwright', 'install', 'chromium'],
                               cwd=ROOT, check=True, timeout=480)
        except (OSError, subprocess.SubprocessError):
            print('Browser provisioning did not complete. Check package or Chromium download access.', file=sys.stderr)
            return 1
        status = probe()
    print(status['detail'], file=sys.stdout if status['session_open'] else sys.stderr)
    if not status['session_open']:
        if sys.platform.startswith('linux') and status['status'] == 'launch_failed':
            print('A Linux administrator may need to run: python -m playwright install-deps chromium', file=sys.stderr)
        return 1
    print('Verified local Chromium launch. Browser runtime and approval settings were not changed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
