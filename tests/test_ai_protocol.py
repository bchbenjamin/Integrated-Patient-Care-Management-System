import json
import pytest
from app.services.ai_protocol import make_ui_action, extract_ui_action, tool_result_for_model


def test_ui_action_round_trip_is_versioned_and_typed():
    encoded = make_ui_action("appointment_confirmation", {"date": "2027-01-15"})
    envelope = json.loads(encoded)
    assert envelope["protocol_version"] == 1
    assert envelope["kind"] == "ui_action"
    assert extract_ui_action(encoded) == {
        "type": "appointment_confirmation",
        "payload": {"date": "2027-01-15"},
    }


def test_ui_action_rejects_unknown_type():
    with pytest.raises(ValueError):
        make_ui_action("arbitrary_html", {"html": "<script>bad()</script>"})


@pytest.mark.parametrize("raw", [
    "not json",
    json.dumps({"protocol_version": 2, "kind": "ui_action", "action": {"type": "appointment_confirmation", "payload": {}}}),
    json.dumps({"protocol_version": 1, "kind": "ui_action", "action": {"type": "arbitrary_html", "payload": {}}}),
    json.dumps({"protocol_version": 1, "kind": "ui_action", "action": {"type": "appointment_confirmation", "payload": "not an object"}}),
])
def test_ui_action_decoder_rejects_malformed_or_untrusted_envelopes(raw):
    assert extract_ui_action(raw) is None


def test_model_receives_safe_summary_not_ui_payload():
    action = {"type": "appointment_confirmation", "payload": {"doctor_id": 123}}
    summary = tool_result_for_model("private envelope", action)
    assert "confirmation form" in summary
    assert "123" not in summary
    assert "submitted" in summary


class StubTool:
    def __init__(self, name):
        self.name = name


def test_tool_registry_enforces_role_scoped_advertising_and_dispatch_allowlist():
    from app.services.tool_registry import ToolRegistry
    patient_tool = StubTool("get_my_appointments")
    doctor_tool = StubTool("get_patient_record")
    registry = ToolRegistry({"patient": [patient_tool], "doctor": [doctor_tool]})
    assert registry.tools_for("patient") == [patient_tool]
    assert registry.allows("patient", "get_my_appointments")
    assert not registry.allows("patient", "get_patient_record")
    assert not registry.allows("doctor", "get_my_appointments")
    assert registry.get("doctor", "get_patient_record") is doctor_tool
