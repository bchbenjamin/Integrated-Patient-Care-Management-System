import asyncio
import pytest
from starlette.requests import Request
from app.routers import ai
from app.services import llm_service


def request(role):
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/chat",
            "headers": [],
            "session": {"user": {"id": 7, "role": role, "full_name": "Demo User"}},
        }
    )


def test_local_model_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LOCAL_LLM_ENABLED", raising=False)
    llm_service._cached_chat_model.cache_clear()
    assert not llm_service.is_chat_model_enabled()
    with pytest.raises(RuntimeError, match="disabled"):
        llm_service.get_chat_model()


def test_patient_ai_returns_safe_fallback_without_calling_model(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_ENABLED", "false")
    monkeypatch.setattr(ai, "is_patient_clinical_advice_request", lambda q: False)
    monkeypatch.setattr(ai, "is_patient_admin_request", lambda q: True)
    monkeypatch.setattr(ai, "fetch_one", lambda *a: {"id": 3, "preferences": None})
    monkeypatch.setattr(ai, "get_chat_model", lambda: (_ for _ in ()).throw(AssertionError("model called")))
    response = asyncio.run(
        ai.chat_endpoint(request("patient"), ai.ChatRequest(query="summarize my dashboard"))
    )
    assert "temporarily disabled" in response["reply"]


def test_doctor_ai_returns_safe_fallback_without_database_or_model(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_ENABLED", "false")
    monkeypatch.setattr(ai, "fetch_one", lambda *a: (_ for _ in ()).throw(AssertionError("database queried")))
    monkeypatch.setattr(ai, "get_chat_model", lambda: (_ for _ in ()).throw(AssertionError("model called")))
    response = asyncio.run(
        ai.doctor_chat_endpoint(request("doctor"), ai.ChatRequest(query="draft a prescription"))
    )
    assert "temporarily disabled" in response["reply"]


def test_deterministic_appointment_draft_still_works_without_llm(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_ENABLED", "false")
    monkeypatch.setattr(ai, "is_patient_clinical_advice_request", lambda query: False)
    monkeypatch.setattr(ai, "is_patient_admin_request", lambda query: True)
    monkeypatch.setattr(ai, "fetch_one", lambda *args: {"id": 3, "preferences": None})
    monkeypatch.setattr(ai, "fetch_all", lambda *args: [{"id": 9, "full_name": "Dr Demo"}])
    from types import SimpleNamespace

    monkeypatch.setattr(
        ai.PatientAITools,
        "draft_appointment",
        SimpleNamespace(invoke=lambda args: ai.make_ui_action("appointment_confirmation", {"doctor_id": 9, "doctor_name": "Dr Demo", "date": "2027-01-15", "time": "10:30", "reason": "General consultation"})),
    )
    response = asyncio.run(
        ai.chat_endpoint(
            request("patient"),
            ai.ChatRequest(query="Book Dr Demo on 2027-01-15 at 10:30"),
        )
    )
    assert "confirm below" in response["reply"]
    assert response["ui_actions"][0]["type"] == "appointment_confirmation"
    assert response["ui_actions"][0]["payload"]["doctor_id"] == 9


def test_patient_can_read_own_prescriptions_without_llm(monkeypatch):
    import json

    monkeypatch.setenv("LOCAL_LLM_ENABLED", "false")
    monkeypatch.setattr(ai, "is_patient_clinical_advice_request", lambda query: False)
    monkeypatch.setattr(ai, "is_patient_admin_request", lambda query: True)
    monkeypatch.setattr(ai, "fetch_one", lambda *args: {"id": 3, "preferences": None})
    from types import SimpleNamespace

    monkeypatch.setattr(
        ai.PatientAITools,
        "get_my_prescriptions",
        SimpleNamespace(
            invoke=lambda args: json.dumps(
                [{"medicine_name": "DemoMed", "dosage": "Demo only", "frequency": "Not for use"}]
            )
        ),
    )
    response = asyncio.run(
        ai.chat_endpoint(request("patient"), ai.ChatRequest(query="show my prescriptions"))
    )
    assert "DemoMed" in response["reply"]
    assert "not medical advice" in response["reply"]


def test_show_my_appointments_is_read_only_not_a_booking(monkeypatch):
    import json

    monkeypatch.setenv("LOCAL_LLM_ENABLED", "false")
    monkeypatch.setattr(ai, "is_patient_clinical_advice_request", lambda query: False)
    monkeypatch.setattr(ai, "is_patient_admin_request", lambda query: True)
    monkeypatch.setattr(ai, "fetch_one", lambda *args: {"id": 3, "preferences": None})
    from types import SimpleNamespace

    monkeypatch.setattr(
        ai.PatientAITools,
        "get_my_appointments",
        SimpleNamespace(
            invoke=lambda args: json.dumps(
                [
                    {
                        "appointment_date": "2027-01-15",
                        "appointment_time": "10:30:00",
                        "doctor_name": "Dr Demo",
                        "status": "scheduled",
                    }
                ]
            )
        ),
    )
    monkeypatch.setattr(
        ai, "fetch_all", lambda *args: (_ for _ in ()).throw(AssertionError("booking path called"))
    )
    response = asyncio.run(ai.chat_endpoint(request("patient"), ai.ChatRequest(query="show my appointments")))
    assert "Dr Demo" in response["reply"]
    assert "read-only" in response["reply"]


def test_patient_tool_call_uses_registered_schema_and_authenticated_patient_id(monkeypatch):
    from langchain_core.messages import AIMessage, ToolMessage
    from types import SimpleNamespace

    monkeypatch.setenv("LOCAL_LLM_ENABLED", "true")
    monkeypatch.setattr(ai, "is_patient_clinical_advice_request", lambda query: False)
    monkeypatch.setattr(ai, "is_patient_admin_request", lambda query: True)
    monkeypatch.setattr(ai, "fetch_one", lambda *args: {"id": 3, "preferences": None})
    invoked = {}

    class FakeModel:
        def bind_tools(self, tools):
            self.tool_names = {item.name for item in tools}
            assert "get_my_appointments" in self.tool_names
            assert "draft_prescription_ai" not in self.tool_names
            return self

        def invoke(self, messages):
            if not any(isinstance(item, ToolMessage) for item in messages):
                return AIMessage(content="", tool_calls=[{
                    "name": "get_my_appointments",
                    "args": {"patient_id": 999, "upcoming_only": True},
                    "id": "call-test-1",
                    "type": "tool_call",
                }])
            return AIMessage(content="I checked your recorded appointments.")

    monkeypatch.setattr(ai, "get_chat_model", lambda: FakeModel())
    monkeypatch.setattr(
        ai.PatientAITools,
        "get_my_appointments",
        SimpleNamespace(invoke=lambda args: invoked.update(args) or "[]"),
    )
    response = asyncio.run(
        ai.chat_endpoint(request("patient"), ai.ChatRequest(query="Could you look up my records?"))
    )
    assert invoked["patient_id"] == 3
    assert invoked["patient_id"] != 999
    assert response["reply"] == "I checked your recorded appointments."
    assert response["ui_actions"] == []
