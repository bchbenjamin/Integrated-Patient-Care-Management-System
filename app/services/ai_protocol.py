"""Versioned protocol for structured assistant tool results and UI actions."""
from __future__ import annotations
import json
from typing import Any

PROTOCOL_VERSION = 1
UI_ACTION_TYPES = frozenset({"appointment_confirmation", "prescription_confirmation", "condition_update_confirmation", "preferences_update_confirmation"})

def make_ui_action(action_type: str, payload: dict[str, Any]) -> str:
    """Serialize a server-created UI action for use as a tool result."""
    if action_type not in UI_ACTION_TYPES:
        raise ValueError("Unsupported UI action type.")
    if not isinstance(payload, dict):
        raise TypeError("UI action payload must be an object.")
    return json.dumps({"protocol_version": PROTOCOL_VERSION, "kind": "ui_action", "action": {"type": action_type, "payload": payload}}, separators=(",", ":"), default=str)

def extract_ui_action(tool_result: Any) -> dict[str, Any] | None:
    """Decode only known, versioned server action envelopes."""
    if not isinstance(tool_result, str):
        return None
    try:
        envelope = json.loads(tool_result)
    except (TypeError, ValueError):
        return None
    if not isinstance(envelope, dict) or envelope.get("protocol_version") != PROTOCOL_VERSION or envelope.get("kind") != "ui_action":
        return None
    action = envelope.get("action")
    if not isinstance(action, dict) or action.get("type") not in UI_ACTION_TYPES or not isinstance(action.get("payload"), dict):
        return None
    return {"type": action["type"], "payload": action["payload"]}

def tool_result_for_model(tool_result: Any, action: dict[str, Any] | None = None) -> str:
    """Keep presentation envelopes out of the model's conversational prose."""
    if action:
        return "A confirmation form is ready for user review. Nothing has been submitted or changed yet."
    return tool_result if isinstance(tool_result, str) else json.dumps(tool_result, default=str)
