# Voice Assistant: Manufacturing RAG Chatbot

## Backend
- [x] Add `backend/voice/audio_processor.py` (audio normalization, resample to 16kHz, trim/denoise hooks)
- [x] Add `backend/voice/speech_to_text.py` using faster-whisper (async transcription, multilingual, push-to-talk handling)
- [x] Add `backend/voice/text_to_speech.py` using edge-tts (generate audio bytes)
- [x] Add `backend/voice/safety_intent.py` safety command detection + template responses
- [x] Add `backend/voice/voice_query_service.py` orchestrator (STT -> safety/RAG -> TTS)
- [x] Extend `backend/api/models.py` with request/response models for `/voice-query`
- [x] Add `POST /voice-query` in `backend/api/routes.py`
  - [x] Accept audio upload (microphone blob) + optional session_id/top_k/language/push_to_talk/safety_mode
  - [x] Run STT -> RAG retrieval (existing `state.query()`)
  - [x] Safety command recognition (override response)
  - [x] Generate TTS audio and return base64 WAV to frontend

## Dependencies & Config
- [x] Update `manufacturing-rag/backend/requirements.txt` (faster-whisper, edge-tts, soundfile, pydub)
- [x] Note: ffmpeg is currently not found on the system; backend falls back (best-effort) but audio quality may depend on codec support.

## Frontend
- [x] Add `frontend/src/utils/voiceApi.js` with `voiceQuery(...)`
- [x] Update `frontend/src/components/ChatInterface.jsx`
  - [x] Microphone push-to-talk button + recording indicator
  - [x] Display transcript (final) after backend STT completes
  - [x] Play returned TTS audio
  - [x] Keep existing text chat working

## Verification
- [ ] Run backend (`start-local.sh`) and confirm `/voice-query`.
- [ ] Run frontend and test end-to-end voice query + playback.

