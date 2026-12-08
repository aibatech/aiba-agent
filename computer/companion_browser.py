"""Disposable HTTPS reads on a paired computer, inside operator-owned origins."""
from __future__ import annotations

import socket
from urllib.parse import urlsplit

from security.egress_proxy import EgressDenied, PinnedEgressProxy
from security.urlguard import forbidden_open_target
from tools.browser_session import BrowserSession, _PlaywrightDriver


def _https_host(value: str, *, origin=False) -> str:
    if not isinstance(value,str) or not 1<=len(value)<=2048 or any(c.isspace() or c=='\\' for c in value):
        raise ValueError('A clean HTTPS address is required')
    parsed=urlsplit(value)
    if (parsed.scheme!='https' or not parsed.hostname or parsed.port not in (None,443)
            or parsed.query or parsed.fragment or forbidden_open_target(value) is not None
            or (origin and parsed.path not in ('','/')) or not parsed.hostname.isascii()):
        raise ValueError('Only an exact public HTTPS origin and a credential-free path are allowed')
    return parsed.hostname.lower()


class CompanionBrowser:
    def __init__(self, origins: list[str]):
        if not 1<=len(origins)<=5:
            raise ValueError('List between one and five exact HTTPS origins')
        self.hosts=frozenset(_https_host(value,origin=True) for value in origins)

    def guard(self,url: str) -> str | None:
        try:
            if _https_host(url) in self.hosts:
                return None
        except ValueError:
            pass
        return 'The address is outside the companion browser origins'

    def resolve(self,host,port,*args,**kwargs):
        if not isinstance(host,str) or host.lower() not in self.hosts or port!=443:
            raise EgressDenied('Outside the approved companion browser origins')
        # The owning PinnedEgressProxy rejects all non-global answers and
        # connects to the exact public address it reviewed.
        return socket.getaddrinfo(host,port,*args,**kwargs)

    def read(self,url: str) -> dict:
        if self.guard(url) is not None:
            raise ValueError('Address not approved by the companion operator')
        driver=_PlaywrightDriver(url_check=self.guard,egress=PinnedEgressProxy(resolver=self.resolve),read_only=True)
        browser=BrowserSession(driver=driver,enabled=True)
        try:
            navigation=browser.open(url,timeout_ms=12000)
            if not navigation.ok or self.guard((navigation.output or {}).get('url','')) is not None:
                raise ValueError('The browser did not confirm an approved HTTPS navigation')
            state,body=browser.state(),browser.page_text()
            page=state.output or {}
            if not state.ok or not body.ok or page.get('url')!=navigation.output.get('url'):
                raise ValueError('The browser did not confirm a stable page and readable HTML')
            title=str(page.get('title',''))[:240]
            text=str((body.output or {}).get('text','')).strip()[:12000]
            if not text:
                raise ValueError('Page has no readable public HTML')
            return {'requested_url':url,'url':page['url'],'title':title,'text':text,'readback_verified':True}
        finally:
            browser.close_session()
