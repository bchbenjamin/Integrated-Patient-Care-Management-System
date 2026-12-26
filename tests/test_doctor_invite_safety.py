import asyncio
from types import SimpleNamespace
from app.routers import dashboard


def test_admin_can_create_local_doctor_account_without_email(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_one", lambda *args: {"id": 1})
    captured = {}
    def create(email, initial_password, full_name, **kwargs):
        captured.update(email=email, initial_password=initial_password, full_name=full_name, **kwargs)
        return True, "created"
    monkeypatch.setattr("app.core.auth.create_doctor", create)
    request = SimpleNamespace(session={"user": {"id": 1, "role": "admin"}})
    response = asyncio.run(dashboard.add_doctor(
        request, "Demo Doctor", "doctor@example.test", 1, 5, "unit-test-only"
    ))
    assert response.status_code == 303
    assert response.headers["location"] == "/admin_dashboard?doctor_created=1"
    assert captured["email"] == "doctor@example.test"


def test_non_admin_cannot_create_doctor():
    request = SimpleNamespace(session={"user": {"id": 2, "role": "doctor"}})
    response = asyncio.run(dashboard.add_doctor(
        request, "Demo Doctor", "doctor@example.test", 1, 5, "unit-test-only"
    ))
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
