"""Session-bound, one-time OAuth state tokens."""
from __future__ import annotations
import secrets
from collections.abc import MutableMapping

def issue_oauth_state(session: MutableMapping, key: str) -> str:
    state = secrets.token_urlsafe(32)
    session[key] = state
    return state

def consume_oauth_state(session: MutableMapping, key: str, supplied: str | None) -> bool:
    expected = session.pop(key, None)
    if not isinstance(expected, str) or not isinstance(supplied, str) or not supplied:
        return False
    return secrets.compare_digest(expected, supplied)
