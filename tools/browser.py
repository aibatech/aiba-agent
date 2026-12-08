"""Read a public page in a fresh browser with no shared cookies or tabs."""
from .base import ToolResult
from .browser_session import BrowserSession
from security.urlguard import forbidden_open_target, public_peer_reason


def _public_url(url: str) -> bool:
    return forbidden_open_target(url) is None and public_peer_reason(url) is None


def browser_fetch(url: str) -> ToolResult:
    # Use the same pinned egress, guarded redirects and browser dependency
    # diagnostics as the persistent browser, but never its session data.
    session = BrowserSession(enabled=True)
    try:
        result = session.open(url, timeout_ms=30000)
        if not result.ok:
            return result
        page = session.page_text()
        if not page.ok:
            return ToolResult(False, error='Could not read rendered page text.')
        return ToolResult(True, {'url': result.output['url'], 'text': page.output['text'][:20000]})
    finally:
        session.close_session()
