# Private voice dictation

Ease Health dictation records audio in the browser with `MediaRecorder`, then sends the short clip to the authenticated `POST /voice/transcribe` endpoint. The app forwards it to Voicebox on the private Docker network using the OpenAI-compatible `/v1/audio/transcriptions` endpoint.

## Privacy and safety

- Browser Web Speech / SpeechRecognition is not used for dictation.
- Audio is not sent to OpenWhispr Cloud or another third-party transcription provider.
- Voicebox is bound to the VM loopback address; the app reaches it over the private Compose network.
- Audio is held in memory for the request and is not written to the app database or upload directory.
- The endpoint requires an authenticated Ease Health session and validates audio type and size.
- Transcripts are inserted into the existing message box only. The patient reviews, edits and explicitly sends them.
- Dictation is a convenience feature, not a clinical transcription system. Verify medicine names, strengths, dates and numbers against source records.

## Local development

The Compose project builds Voicebox v0.2.16 from the pinned public source commit `bc12fd81f3d57bd8d40dd7c73904b7aad9784344` because anonymous GHCR pulls are unavailable on this VM. Its default CPU STT model is Distil-Whisper Small English (int8), with a four-thread cap. The first implementation explicitly requests English to match that model. The API key is stored outside the repository in `/home/ubuntu/ease-health-work/voicebox.env` (mode 0600). The app calls `http://voicebox:8790`.

Voice input is controlled by `VOICE_INPUT_ENABLED`; enable it only when the local service is healthy and the private API key is configured. The browser limits recordings to 60 seconds; the API enforces a 10 MiB upload cap. Audio is transcribed after the user presses Finish, not streamed live, and is not sent automatically.

The optional TTS toggle still uses browser speech synthesis. It is separate from dictation and can be disabled in chat settings.
