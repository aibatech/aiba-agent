"""Opt-in, fixed, guarded browser readback; no model call or existing tabs."""
import socket
from threading import Lock
from urllib.parse import urlsplit

from security.egress_proxy import EgressDenied, PinnedEgressProxy
from security.urlguard import forbidden_open_target
from tools.browser_session import BrowserSession, _PlaywrightDriver

PUBLIC_CHECK_URL='https://example.com/'
_PUBLIC_TITLE='Example Domain'
_PROBE_LOCK=Lock()


def _fixture_guard(url: str) -> str | None:
    try:
        denied=forbidden_open_target(url)
        if denied is not None:
            return denied
        target=urlsplit(url)
        if target.scheme=='https' and target.hostname=='example.com' and target.port in (None,443):
            return None
    except ValueError:
        pass
    return 'Outside the fixed public browser check'



def _fixture_resolution(host,port,*args,**kwargs):
    if host.lower()!='example.com' or port!=443:
        raise EgressDenied('Outside the fixed public browser check')
    return socket.getaddrinfo(host,port,*args,**kwargs)


def _disposable_browser():
    egress=PinnedEgressProxy(resolver=_fixture_resolution)
    return BrowserSession(driver=_PlaywrightDriver(url_check=_fixture_guard,egress=egress),enabled=True)


def verify_public_browser() -> dict:
    """Keep launch, navigation and known-content evidence independently visible."""
    evidence={'url':PUBLIC_CHECK_URL,'startup_verified':False,'navigation_verified':False,
              'content_verified':False,'status':'busy',
              'detail':'A public browser check is already running. Review its result before retrying.'}
    if not _PROBE_LOCK.acquire(blocking=False):
        return evidence
    browser=None
    try:
        browser=_disposable_browser()
        launch=browser.node_status().output or {}
        if launch.get('session_open') is not True:
            return {**evidence,'status':launch.get('status','launch_failed'),
                    'detail':launch.get('detail','Chromium startup could not be verified.')}
        evidence.update(startup_verified=True)
        navigation=browser.open(PUBLIC_CHECK_URL,timeout_ms=12000)
        if not navigation.ok or (navigation.output or {}).get('url')!=PUBLIC_CHECK_URL:
            return {**evidence,'status':'navigation_unverified',
                    'detail':'Chromium launched, but AIBA could not verify loading the expected public URL.'}
        evidence.update(navigation_verified=True)
        state,body=browser.state(),browser.page_text()
        if not state.ok or not body.ok or (state.output or {}).get('url')!=PUBLIC_CHECK_URL or (
                state.output or {}).get('title')!=_PUBLIC_TITLE or _PUBLIC_TITLE not in (body.output or {}).get('text',''):
            return {**evidence,'status':'content_unverified',
                    'detail':'The public URL opened, but AIBA could not read the expected title and text.'}
        return {**evidence,'content_verified':True,'status':'verified',
                'detail':'Chromium launched, opened the public test page, and read the expected title and text.'}
    finally:
        try:
            if browser is not None:
                browser.close_session()
        finally:
            _PROBE_LOCK.release()
