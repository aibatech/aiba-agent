"""Authenticated, bounded HTTPS requests to an operator-configured node."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import hmac
import http.client
import json
import re
import secrets
import ssl
from threading import Lock
import time
from urllib.parse import urlsplit

ACTION_PATH = '/v1/action'
MAX_REQUEST_BYTES = 8192
MAX_REPLY_BYTES = 8*1024*1024


class RemoteNodeAuthError(PermissionError):
    pass


def sign_request(token: str, method: str, path: str, body: bytes, timestamp: int, nonce: str) -> str:
    digest = hashlib.sha256(body).hexdigest()
    canonical = f'{timestamp}\n{nonce}\n{method.upper()}\n{path}\n{digest}'.encode()
    return hmac.new(token.encode(), canonical, hashlib.sha256).hexdigest()


def verify_request(token: str, method: str, path: str, body: bytes, timestamp: int, nonce: str,
                   signature: str, now: int | None = None, max_skew: int = 60) -> bool:
    current = int(time.time() if now is None else now)
    if abs(current-int(timestamp)) > max_skew or not re.fullmatch(r'[0-9a-f]{64}', signature or ''):
        return False
    expected = sign_request(token, method, path, body, int(timestamp), nonce)
    return hmac.compare_digest(expected, signature)


class RemoteNodeRequestVerifier:
    """Track accepted nonces through the entire signed timestamp validity window."""
    def __init__(self, token: str, max_skew: int = 60, max_nonces: int = 4096):
        if len(token) < 32:
            raise ValueError('Remote node token is too short')
        self.token = token
        self.max_skew = max(1, int(max_skew))
        self.max_nonces = max(1, int(max_nonces))
        self._seen: dict[str, int] = {}
        self._lock = Lock()

    def verify(self, method: str, path: str, body: bytes, timestamp: str, nonce: str,
               signature: str, now: int | None = None) -> bool:
        try:
            ts = int(timestamp)
        except (TypeError, ValueError):
            return False
        current = int(time.time() if now is None else now)
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', nonce or '') or not verify_request(
                self.token, method, path, body, ts, nonce, signature, now=current, max_skew=self.max_skew):
            return False
        with self._lock:
            self._seen = {n: deadline for n, deadline in self._seen.items() if deadline >= current}
            if nonce in self._seen or len(self._seen) >= self.max_nonces:
                return False  # Never evict still-valid nonces just to admit new requests.
            self._seen[nonce] = ts+self.max_skew
        return True


@dataclass
class RemoteNodeTransport:
    base_url: str
    token: str = field(repr=False)
    cert_sha256: str = ''
    timeout_s: float = 10
    ca_file: str | None = None
    host: str = field(init=False)
    port: int = field(init=False)

    def __post_init__(self):
        parts = urlsplit(self.base_url)
        if (parts.scheme != 'https' or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.path not in ('', '/')
                or parts.query or parts.fragment or any(c.isspace() for c in self.base_url)):
            raise ValueError('Remote node requires an HTTPS origin without credentials or a path')
        if len(self.token) < 32:
            raise ValueError('Remote node token is too short')
        self.cert_sha256 = self.cert_sha256.lower().replace(':','')
        if self.cert_sha256 and not re.fullmatch(r'[0-9a-f]{64}', self.cert_sha256):
            raise ValueError('Invalid remote node certificate fingerprint')
        self.host, self.port = parts.hostname, parts.port or 443

    def call(self, action: str, arguments: dict) -> dict:
        body = json.dumps({'action':action, 'arguments':arguments}, separators=(',',':'), allow_nan=False).encode()
        if len(body) > MAX_REQUEST_BYTES:
            raise ValueError('Remote node request is too large')
        ctx = ssl.create_default_context(cafile=self.ca_file)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        # http.client does not consult proxy env vars or follow redirects. Pin
        # the authenticated peer before sending even the signed request body.
        connection = http.client.HTTPSConnection(self.host, self.port, context=ctx, timeout=self.timeout_s)
        try:
            connection.connect()
            if self.cert_sha256:
                sock = connection.sock
                cert = sock.getpeercert(binary_form=True) if isinstance(sock,ssl.SSLSocket) else None
                if not hmac.compare_digest(hashlib.sha256(cert or b'').hexdigest(),self.cert_sha256):
                    raise RemoteNodeAuthError('Remote node TLS certificate pin mismatch')
            ts, nonce = int(time.time()), secrets.token_urlsafe(18)
            signature = sign_request(self.token, 'POST', ACTION_PATH, body, ts, nonce)
            connection.request('POST', ACTION_PATH, body=body, headers={'Content-Type':'application/json',
                'X-AIBA-Timestamp':str(ts), 'X-AIBA-Nonce':nonce, 'X-AIBA-Signature':signature})
            response = connection.getresponse()
            if response.status != 200:
                raise RemoteNodeAuthError('Remote node rejected the authenticated request')
            data = response.read(MAX_REPLY_BYTES+1)
        finally:
            connection.close()
        if len(data) > MAX_REPLY_BYTES:
            raise RemoteNodeAuthError('Remote node response exceeds its size limit')
        result = json.loads(data)
        if not isinstance(result,dict):
            raise RemoteNodeAuthError('Invalid remote node response')
        return result
