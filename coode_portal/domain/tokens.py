"""Digests for opaque invitation and inventory tokens."""
import hashlib


def source_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
