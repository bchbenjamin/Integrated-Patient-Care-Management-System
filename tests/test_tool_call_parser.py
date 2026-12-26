from types import SimpleNamespace
from app.routers.ai import normalize_tool_calls


def test_normalize_qwen_tool_call_text():
    message = SimpleNamespace(
        tool_calls=[],
        content='<tool_call>\n{"name":"draft_appointment","arguments":{"doctor_name":"Dr Jane Smith","date":"2026-12-29","time":"09:30"}}\n</tool_call>',
    )
    calls = normalize_tool_calls(message)
    assert len(calls) == 1
    assert calls[0]["name"] == "draft_appointment"
    assert calls[0]["args"]["time"] == "09:30"
    assert calls[0]["id"].startswith("qwen-")


def test_native_tool_calls_are_preserved():
    native = [{"name": "x", "args": {}, "id": "call-1", "type": "tool_call"}]
    message = SimpleNamespace(tool_calls=native, content="")
    assert normalize_tool_calls(message) == native


def test_malformed_qwen_tool_call_is_ignored():
    message = SimpleNamespace(tool_calls=[], content="<tool_call>{bad}</tool_call>")
    assert normalize_tool_calls(message) == []
