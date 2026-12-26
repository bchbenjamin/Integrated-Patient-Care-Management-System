import asyncio
from starlette.requests import Request
from app.routers import dashboard


def _request(role):
    return Request({"type":"http","method":"POST","path":"/admin/add_doctor",
        "headers":[],"session":{"user":{"id":1,"role":role}}})


def test_non_admin_cannot_create_doctor():
    response=asyncio.run(dashboard.add_doctor(_request("doctor"),"Dr Demo",
        "demo@example.test",1,5,"StrongPass1!"))
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_admin_creates_doctor_using_hashed_account_service(monkeypatch):
    monkeypatch.setattr(dashboard,"fetch_one",lambda *args:{"id":1})
    created={}
    def fake_create_doctor(email, password, full_name, **kwargs):
        created.update(email=email, password=password, full_name=full_name, **kwargs)
        return True, "created"
    monkeypatch.setattr("app.core.auth.create_doctor", fake_create_doctor)
    response=asyncio.run(dashboard.add_doctor(_request("admin"),"Dr Demo",
        "DEMO@example.test",1,5,"StrongPass1!"))
    assert response.status_code == 303
    assert response.headers["location"] == "/admin_dashboard?doctor_created=1"
    assert created["email"] == "demo@example.test"
    assert created["password"] == "StrongPass1!"
    assert created["specialty_id"] == 1


def test_admin_rejects_invalid_specialty(monkeypatch):
    monkeypatch.setattr(dashboard,"fetch_one",lambda *args:None)
    response=asyncio.run(dashboard.add_doctor(_request("admin"),"Dr Demo",
        "demo@example.test",999,5,"StrongPass1!"))
    assert response.headers["location"].endswith("doctor_error=invalid_specialty")
