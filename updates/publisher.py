"""Pinned publisher authentication; trust never comes from downloaded metadata."""
import base64
import json
import re
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from security.private_file import read_private_text


def canonical_manifest(manifest):
    fields=('version','url','sha256','commit','key_id')
    if any(not isinstance(manifest.get(k),str) for k in fields):
        raise ValueError('Signed release identity is incomplete')
    if not re.fullmatch(r'[0-9a-f]{40}',manifest['commit']):raise ValueError('Exact release commit required')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',manifest['key_id']):raise ValueError('Invalid publisher key identity')
    return b'AIBA-UPDATE-MANIFEST-v1\n'+json.dumps({k:manifest[k] for k in fields},sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()


def verify_manifest(manifest,trust_path:Path):
    """Verify on check, stage and apply, including after local key revocation."""
    try:
        payload=canonical_manifest(manifest)
        raw=read_private_text(trust_path)
        if len(raw)>65536:raise ValueError()
        keys=json.loads(raw)
        if not isinstance(keys,dict) or len(keys)>32:raise ValueError()
        encoded=keys.get(manifest['key_id'])
        if not isinstance(encoded,str):raise ValueError()
        public=Ed25519PublicKey.from_public_bytes(base64.b64decode(encoded,validate=True))
        signature=base64.b64decode(manifest['signature'],validate=True)
        public.verify(signature,payload)
    except Exception:
        raise ValueError('Publisher signature is missing, invalid or untrusted. Provision the owner-verified public key in config/update_publishers.json; never trust a key supplied by the update.') from None
    return manifest
