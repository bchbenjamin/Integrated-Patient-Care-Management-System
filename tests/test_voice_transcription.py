import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from app.routers import voice
from app.services.voice_transcription import audio_extension, max_audio_bytes, normalize_language, voice_input_enabled


class Request:
    session = {"user": {"id": 7}}


class Anonymous:
    session = {}


def make_upload(content_type="audio/webm", filename="dictation.webm", data=b"x" * 512):
    return UploadFile(file=BytesIO(data), filename=filename, headers=Headers({"content-type": content_type}))


def test_audio_type_and_language_validation(monkeypatch):
    assert audio_extension("audio/webm;codecs=opus", "x.webm") == ".webm"
    assert audio_extension("image/png", "fake.wav") is None
    assert normalize_language("en-IN") == "en"
    assert normalize_language("../../etc") is None


def test_voice_input_is_opt_in(monkeypatch):
    monkeypatch.delenv("VOICE_INPUT_ENABLED", raising=False)
    assert not voice_input_enabled()
    monkeypatch.setenv("VOICE_INPUT_ENABLED", "true")
    assert voice_input_enabled()


def test_upload_limit_is_bounded(monkeypatch):
    monkeypatch.setenv("VOICE_MAX_UPLOAD_BYTES", "999999999")
    assert max_audio_bytes() == 20 * 1024 * 1024


def test_voice_status_requires_login(monkeypatch):
    monkeypatch.setattr(voice, "voice_input_enabled", lambda: True)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.voice_status(Anonymous()))
    assert exc.value.status_code == 403


def test_transcription_requires_login(monkeypatch):
    monkeypatch.setattr(voice, "voice_input_enabled", lambda: True)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.voice_transcribe(Anonymous(), make_upload()))
    assert exc.value.status_code == 403


def test_transcription_is_opt_in_and_validates_upload(monkeypatch):
    monkeypatch.setattr(voice, "voice_input_enabled", lambda: False)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.voice_transcribe(Request(), make_upload()))
    assert exc.value.status_code == 503
    monkeypatch.setattr(voice, "voice_input_enabled", lambda: True)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.voice_transcribe(Request(), make_upload("image/png", "bad.png")))
    assert exc.value.status_code == 415
    monkeypatch.setattr(voice, "max_audio_bytes", lambda: 256 * 1024)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.voice_transcribe(Request(), make_upload(data=b"x" * (256 * 1024 + 1))))
    assert exc.value.status_code == 413


def test_transcription_returns_editable_text(monkeypatch):
    async def fake_transcribe(*args, **kwargs):
        return "Hello from local speech recognition."
    monkeypatch.setattr(voice, "voice_input_enabled", lambda: True)
    monkeypatch.setattr(voice, "transcribe_with_voicebox", fake_transcribe)
    result = asyncio.run(voice.voice_transcribe(Request(), make_upload(), "en"))
    assert result == {"text": "Hello from local speech recognition.", "provider": "local"}
