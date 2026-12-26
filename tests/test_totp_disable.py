import asyncio

import pyotp
from starlette.requests import Request

from app.routers import auth


def _request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/settings/totp/disable",
            "headers": [],
            "session": {"user": {"id": 42, "role": "patient"}},
        }
    )


def test_totp_disable_rejects_invalid_code_without_changing_account(monkeypatch):
    secret = pyotp.random_base32()
    monkeypatch.setattr(
        "app.core.db.fetch_one",
        lambda *args: {"totp_secret": secret, "totp_enabled": True},
    )
    updates = []
    monkeypatch.setattr(auth, "execute_query", lambda *args: updates.append(args))

    response = asyncio.run(auth.disable_totp(_request(), code="000000"))

    assert response.headers["location"] == "/settings/totp?error=invalid_code"
    assert not updates


def test_totp_disable_requires_valid_code_and_clears_secret(monkeypatch):
    secret = pyotp.random_base32()
    monkeypatch.setattr(
        "app.core.db.fetch_one",
        lambda *args: {"totp_secret": secret, "totp_enabled": True},
    )
    updates = []
    monkeypatch.setattr(auth, "execute_query", lambda *args: updates.append(args))

    response = asyncio.run(auth.disable_totp(_request(), code=pyotp.TOTP(secret).now()))

    assert response.headers["location"] == "/settings/totp?disabled=1"
    assert len(updates) == 1
    assert "totp_secret = NULL" in updates[0][0]
