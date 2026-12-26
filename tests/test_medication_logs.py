import asyncio
from datetime import date
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.routers import dashboard


def _request(role, user_id=7):
    return Request({
        "type": "http", "method": "POST", "path": "/api/medication/log",
        "headers": [], "session": {"user": {"id": user_id, "role": role}},
    })


def test_patient_cannot_log_another_patients_prescription(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_one", lambda *args: None)
    writes = []
    monkeypatch.setattr(dashboard, "execute_query", lambda *args: writes.append(args))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dashboard.log_medication(_request("patient"), prescription_id=123))
    assert exc.value.status_code == 403
    assert not writes


def test_patient_can_log_only_owned_active_prescription(monkeypatch):
    calls = iter([
        {"id": 123, "start_date": None, "end_date": None},
        None,
    ])
    monkeypatch.setattr(dashboard, "fetch_one", lambda *args: next(calls))
    writes = []
    monkeypatch.setattr(dashboard, "execute_query", lambda *args: writes.append(args))
    response = asyncio.run(dashboard.log_medication(_request("patient"), prescription_id=123))
    assert response.headers["location"] == "/patient_dashboard"
    assert len(writes) == 1


def test_doctor_cannot_log_another_doctors_prescription(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_one", lambda *args: None)
    writes = []
    monkeypatch.setattr(dashboard, "execute_query", lambda *args: writes.append(args))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dashboard.log_medication_doctor(
            _request("doctor"), prescription_id=123, date_taken=date.today().isoformat()
        ))
    assert exc.value.status_code == 403
    assert not writes


def test_appointment_status_rejects_unknown_values():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(dashboard.update_appointment(_request("doctor"), id=1, status="approved"))
    assert exc.value.status_code == 422
