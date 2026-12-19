"""Shared safe-URL / SSRF policy for outbound network opens.

This is the single authoritative place for deciding whether an http(s) URL
may be opened, navigated to, or fetched. Both desktop "open URL" computer
control and browser automation consult this module so the protections can
never drift apart.

It blocks (returns a reason string / True-for-forbidden):

  * non-http(s) schemes (file:, ftp:, javascript:, …),
  * hostnames with no host,
  * loopback, link-local, RFC-1918 private, CGNAT, multicast and reserved
    IPv4 ranges — including canonical numeric/hex/octal/dotted aliases,
    shorthand IPv4 (e.g. ``127.1``, ``127.0.1``), and flat integer shorthand
    (e.g. ``127.0.0.1``, ``2130706433``, ``0x7f000001``, ``0177.0.0.1``),
  * IPv6 loopback, link-local, unique-local, multicast, unspecified,
    non-canonical forms, and IPv4-mapped IPv6 addresses (e.g.
    ``::ffff:127.0.0.1``),
  * well-known metadata/internal hostnames (localhost, *.localhost,
    metadata.google.internal, kubernetes.default.svc, *.local).

Ordinary public hostnames are *not* resolved here — DNS resolution is left to
the network layer, and the caller may add its own DNS-level check (blocking
resolutions that don't land on global addresses) when it performs the fetch.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

_BLOCKED_HOST_NAMES = frozenset(
    {
        "localhost",
        "metadata.google.internal",
        "metadata",
        "kubernetes.default.svc",
    }
)

# Unsafe (non-http(s)) schemes are refused outright. Navigation/opener tools
# only ever issue http(s) requests.
_ALLOWED_SCHEMES = frozenset({"http", "https"})


def _parse_int_part(part: str) -> int | None:
    if not part:
        return None
    try:
        if part.lower().startswith("0x"):
            val = int(part, 16)
        elif len(part) > 1 and part.startswith("0"):
            val = int(part, 8)
        else:
            val = int(part, 10)
    except (TypeError, ValueError):
        return None
    return val if val >= 0 else None


def parse_ip_int(host: str) -> int | None:
    """Best-effort integer form of an IPv4 literal (incl. hex/octal/int shorthand).

    Returns None when *host* is not a flat base-0 integer literal.
    """
    try:
        return int(host, 0)
    except (TypeError, ValueError):
        return None


def ipv4_to_int(host: str) -> int | None:
    """Parse dotted IPv4 literal into a 32-bit int.

    Supports canonical 4-part ``a.b.c.d`` as well as POSIX ``inet_aton``
    1/2/3-part shorthand forms (e.g. ``127.1``, ``127.0.1``). Octets may be
    decimal, hex (0x..), or octal (leading 0), matching the loose numeric
    grammar browsers accept, so aliases like ``0177.0.0.1`` still map to
    loopback. Returns None when not a valid numeric IPv4 literal.
    """
    if not host:
        return None
    parts = host.split(".")
    if not (1 <= len(parts) <= 4):
        return None
    values: list[int] = []
    for p in parts:
        val = _parse_int_part(p)
        if val is None:
            return None
        values.append(val)
    if len(values) == 1:
        return values[0] if values[0] <= 0xFFFFFFFF else None
    if len(values) == 2:
        if values[0] > 0xFF or values[1] > 0xFFFFFF:
            return None
        return (values[0] << 24) | values[1]
    if len(values) == 3:
        if values[0] > 0xFF or values[1] > 0xFF or values[2] > 0xFFFF:
            return None
        return (values[0] << 24) | (values[1] << 16) | values[2]
    if any(v > 0xFF for v in values):
        return None
    return (values[0] << 24) | (values[1] << 16) | (values[2] << 8) | values[3]


def _is_non_global_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        not addr.is_global
        or addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def in_rfc1918_or_special(n: int) -> bool:
    if n < 0 or n > 0xFFFFFFFF:
        return True
    # 0.0.0.0/8 'this network', 10/8 private, 100.64.0.0/10 CGNAT,
    # 127/8 loopback, 169.254.0.0/16 link-local, 172.16.0.0/12 private,
    # 192.168.0.0/16 private, and 224/4 multicast + 240/4 reserved.
    return (
        ((n >> 24) in (0, 10, 127))
        or ((n >> 22) == 0x19101)              # 100.64.0.0/10
        or (0xAC100000 <= n <= 0xAC1FFFFF)     # 172.16.0.0/12
        or (0xC0A80000 <= n <= 0xC0A8FFFF)     # 192.168.0.0/16
        or ((n >> 16) == 0xA9FE)               # 169.254.0.0/16 link-local
        or (((n >> 28) & 0xF) in (0xE, 0xF))   # multicast 224/4 + reserved 240/4
        or _is_non_global_ip(ipaddress.IPv4Address(n))
    )


def forbidden_host(url: str) -> str | None:
    """Return a reason string if ``url`` targets a forbidden host, else None.

    No network call is made — only the literal host/form is inspected. Ordinary
    public hostnames are allowed here so callers can still decide; the DNS-level
    "must land on a global address" check lives in :func:`public_peer_reason`.
    """
    parts = urlsplit(url)
    if not parts.hostname:
        return "URL has no host."
    host = parts.hostname.strip().lower().strip("[]")
    if not host:
        return "URL has no host."
    if host in _BLOCKED_HOST_NAMES or host.endswith(".localhost") or host.endswith(".local"):
        return "Opening loopback/metadata/local URLs is not allowed."
    # IPv6 literal (contains ':').
    if ":" in host:
        low = host.split("%", 1)[0].lower()
        try:
            addr = ipaddress.ip_address(low)
        except ValueError:
            return "Malformed IPv6 address is not allowed."
        if _is_non_global_ip(addr):
            return "Opening loopback/link-local/private IPv6 addresses is not allowed."
        return None
    # IPv4 & numeric shorthands (incl. 127.1, 127.0.1, hex, octal, flat int).
    n = ipv4_to_int(host) if ("." in host) else parse_ip_int(host)
    if n is not None and in_rfc1918_or_special(n):
        return "Opening loopback/private/internal URLs is not allowed."
    return None


def forbidden_open_target(url: str) -> str | None:
    """Return a reason string if ``url`` may not be opened/navigated/fetched.

    Combines the scheme whitelist and the host-name/IP policy so every network
    open path uses exactly the same rule set.
    """
    parts = urlsplit(url)
    if parts.scheme.lower() not in _ALLOWED_SCHEMES:
        return "Only http(s) URLs are allowed."
    if parts.username or parts.password:
        return "URLs with embedded credentials are not allowed."
    return forbidden_host(url)


def public_peer_reason(url: str) -> str | None:
    """Return a reason string if the resolved DNS peer for ``url`` is not a
    public/global address (connect-time IP enforcement), else None.

    This is the DNS-level complement to :func:`forbidden_open_target`: that
    function refuses literal loopback/private/internal hosts and their numeric
    aliases without resolving, whereas this one resolves an ordinary public
    HOSTNAME right before a connection is authorised and refuses the target when
    its current addresses are not all ``ipaddress.is_global``. It closes the
    DNS-rebinding window where a hostname that public DNS resolves to a
    loopback/private address at connect time would otherwise slip past the
    static host-form guard.

    Honest limits (kept in the implementation contract, not overclaimed):
      * It re-resolves the request target from Python at the moment the request
        is authorised. It does not observe Chromium's own cached socket IP, so a
        browser-side cache that was populated before this check is not re-pinned
        here. Callers that need that stricter guarantee must route the browser
        through a Python-controlled CONNECT proxy (documented seam; opt-in and
        verified only in a real-driver environment).
      * Resolution failure is treated as REFUSED (fail closed): if the name does
        not resolve or only non-global/literal addresses are returned, the peer
        is not allowed.
    """
    parts = urlsplit(url)
    if not parts.hostname:
        return "URL has no host."
    host = parts.hostname.strip().strip("[]")
    port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    return public_host_peer_reason(host, port)


def public_host_peer_reason(host: str, port: int) -> str | None:
    """Connect-time DNS check for a bare (host, port): return a reason string
    if ANY resolved address is non-public (fail closed on a single private /
    loopback / metadata answer, which is exactly how DNS-rebinding attacks
    deliver a bad answer); None only when every resolved address is global."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return f"Could not resolve '{host}' (refusing non-resolvable host)."
    if not infos:
        return f"Could not resolve '{host}' (no addresses)."
    for info in infos:
        sockaddr = info[4]
        ip = sockaddr[0] if isinstance(sockaddr, tuple) else sockaddr
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return f"'{host}' resolved to a non-IP literal — refusing."
        if _is_non_global_ip(addr):
            return f"'{host}' resolved to a non-public address ({ip}) — refusing."
    # Reached only if every returned address is a global public IP.
    return None
