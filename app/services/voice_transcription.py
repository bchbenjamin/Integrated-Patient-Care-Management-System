"""Private, local-only speech transcription adapter for Ease Health."""
import os
import re
import httpx

_AUDIO_TYPES = {
    "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/aac": ".aac", "audio/flac": ".flac",
}
_LANGUAGE_RE = re.compile(r"^[a-zA-Z]{2,3}(?:-[a-zA-Z]{2})?$")


class VoiceboxUnavailable(RuntimeError):
    """The configured local speech service could not complete a request."""


def voice_input_enabled():
    return os.getenv("VOICE_INPUT_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def max_audio_bytes():
    try:
        value = int(os.getenv("VOICE_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    except ValueError:
        value = 10 * 1024 * 1024
    return max(256 * 1024, min(value, 20 * 1024 * 1024))


def audio_extension(content_type, filename):
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    if media_type in _AUDIO_TYPES:
        return _AUDIO_TYPES[media_type]
    if media_type and media_type not in {"application/octet-stream", "binary/octet-stream"}:
        return None
    suffix = os.path.splitext(filename or "")[1].lower()
    return suffix if suffix in set(_AUDIO_TYPES.values()) else None


def normalize_language(language):
    if not language:
        return None
    candidate = language.strip()
    if not _LANGUAGE_RE.fullmatch(candidate):
        return None
    return candidate.split("-", 1)[0].lower()


async def transcribe_with_voicebox(audio, filename, content_type, language=None):
    base_url = os.getenv("VOICEBOX_URL", "http://voicebox:8790").rstrip("/")
    api_key = os.getenv("VOICEBOX_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    data = {"model": os.getenv("VOICEBOX_STT_MODEL_ID", "stt")}
    normalized = normalize_language(language)
    if normalized:
        data["language"] = normalized
    safe_name = "dictation" + (audio_extension(content_type, filename) or ".webm")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(75.0, connect=4.0), trust_env=False) as client:
            response = await client.post(
                f"{base_url}/v1/audio/transcriptions", headers=headers, data=data,
                files={"file": (safe_name, audio, content_type or "application/octet-stream")},
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise VoiceboxUnavailable("Local speech transcription is temporarily unavailable.") from exc
    transcript = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(transcript, str) or not transcript.strip():
        raise VoiceboxUnavailable("The local speech model returned an empty transcript.")
    return transcript.strip()[:20000]
