"""Authenticated endpoints for optional local speech dictation."""
import logging
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from app.services.voice_transcription import VoiceboxUnavailable, audio_extension, max_audio_bytes, transcribe_with_voicebox, voice_input_enabled

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/voice/status")
async def voice_status(request: Request):
    if not request.session.get("user"):
        raise HTTPException(status_code=403, detail="Unauthorized")
    enabled = voice_input_enabled()
    return {"enabled": enabled, "provider": "local" if enabled else None}


@router.post("/voice/transcribe")
async def voice_transcribe(request: Request, file: UploadFile = File(...), language: str | None = Form(default=None)):
    if not request.session.get("user"):
        raise HTTPException(status_code=403, detail="Unauthorized")
    if not voice_input_enabled():
        raise HTTPException(status_code=503, detail="Local voice transcription is not configured.")
    extension = audio_extension(file.content_type or "", file.filename or "")
    if not extension:
        raise HTTPException(status_code=415, detail="Use a supported audio recording format.")
    limit = max_audio_bytes()
    audio = await file.read(limit + 1)
    if len(audio) > limit:
        raise HTTPException(status_code=413, detail="Audio recording is too large. Please record a shorter message.")
    if len(audio) < 256:
        raise HTTPException(status_code=400, detail="The recording was empty. Please try again.")
    try:
        transcript = await transcribe_with_voicebox(audio, file.filename or "dictation", file.content_type or "application/octet-stream", language)
    except VoiceboxUnavailable as exc:
        logger.warning("Local speech transcription unavailable (%s)", type(exc.__cause__).__name__ if exc.__cause__ else "empty_result")
        raise HTTPException(status_code=503, detail="Local transcription is temporarily unavailable. Please try again.") from exc
    return {"text": transcript, "provider": "local"}
