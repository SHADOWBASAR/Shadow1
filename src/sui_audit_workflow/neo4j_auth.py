"""Authentication selection for explicitly unauthenticated local Neo4j endpoints."""

from __future__ import annotations

import os
from urllib.parse import urlsplit


_AUTH_NONE_SCHEMES = frozenset({"bolt", "http", "https"})
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})


def neo4j_driver_auth(uri: str, auth: tuple[str, str]) -> tuple[str, str] | None:
    """Return legacy credentials unless auth-none is explicitly safe for this URI."""
    if os.environ.get("NEO4J_AUTH_NONE") != "1":
        return auth

    parsed = urlsplit(str(uri).strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in _AUTH_NONE_SCHEMES or host not in _LOOPBACK_HOSTS:
        raise ValueError(
            "NEO4J_AUTH_NONE=1 requires a bolt/http/https URI bound to "
            "127.0.0.1 or localhost"
        )
    return None
