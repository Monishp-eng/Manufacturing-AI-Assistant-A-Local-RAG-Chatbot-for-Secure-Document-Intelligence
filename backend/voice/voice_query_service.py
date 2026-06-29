from __future__ import annotations

import base64
import asyncio
from dataclasses import dataclass
from typing import Optional

from backend.rag.manufacturing_engine import get_engine

from backend.voice.safety_intent import detect_safety_intent, safety_response_template
from backend.voice.speech_to_text import SpeechToText
from backend.voice.text_to_speech import TextToSpeech


@dataclass(frozen=True)
class VoiceQueryResult:
    transcript: str
    answer: str
    sources: list[dict]
    language: Optional[str] = None
    detected_intent: Optional[str] = None
    tts_audio_b64: Optional[str] = None


class VoiceQueryService:
    def __init__(self) -> None:
        # Lazily initialized by instances; Whisper/TTS models are heavy.
        self._stt = SpeechToText(model_size="small", device="cpu", compute_type="int8")
        self._tts = TextToSpeech(default_voice="en-US-JennyNeural")

    async def run(
        self,
        audio_bytes: bytes,
        original_filename: str,
        *,
        session_id: Optional[str] = None,
        top_k: Optional[int] = None,
        language: Optional[str] = None,
        push_to_talk: bool = False,
        safety_mode: bool = True,
    ) -> VoiceQueryResult:
        stt_out = await self._stt.transcribe(
            audio_bytes,
            original_filename,
            language=language,
            push_to_talk=push_to_talk,
        )

        transcript = stt_out.get("transcript") or ""
        detected_intent = None
        if safety_mode and transcript.strip():
            si = detect_safety_intent(transcript)
            if si is not None:
                detected_intent = si.intent
                # Safety override: do not rely on retrieval; still keep structured response.
                answer = safety_response_template(si.intent)
                sources: list[dict] = []
            else:
                answer = ""
                sources = []
        else:
            answer = ""
            sources = []

        if not answer:
            engine = get_engine()
            chat_history = None
            if session_id:
                try:
                    # Retrieve the session messages from store
                    from backend.api.routes import _session_store
                    session = _session_store.get_session(session_id)
                    chat_history = session.messages
                except Exception:
                    pass
            rag_result = engine.query(transcript, session_id=session_id, chat_history=chat_history, top_k=top_k)
            answer = rag_result.get("answer", "")
            sources = rag_result.get("sources", [])

        tts_audio = await self._tts.synthesize(answer, language=language)
        tts_b64 = base64.b64encode(tts_audio.audio_bytes).decode("ascii") if tts_audio.audio_bytes else None

        return VoiceQueryResult(
            transcript=transcript,
            answer=answer,
            sources=sources,
            language=stt_out.get("language"),
            detected_intent=detected_intent,
            tts_audio_b64=tts_b64,
        )

