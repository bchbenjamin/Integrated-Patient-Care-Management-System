import asyncio
import pytest
from fastapi import HTTPException
from types import SimpleNamespace
from app.routers import dashboard


@pytest.mark.parametrize("role", ["patient", "doctor", "admin"])
def test_checkout_is_gone_for_every_role(role):
    request = SimpleNamespace(session={"user": {"id": 1, "role": role}})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dashboard.process_checkout(request))
    assert exc.value.status_code == 410
