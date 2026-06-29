from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import edge_tts


@dataclass(frozen=True)
class TTSResult:
    audio_bytes: bytes
    mime_type: str = "audio/wav"
    voice_used: Optional[str] = None
    language: Optional[str] = None


class TextToSpeech:
    """Text-to-speech using edge-tts."""

    def __init__(self, *, default_voice: str = "en-US-JennyNeural") -> None:
        self.default_voice = default_voice

    async def synthesize(
        self,
        text: str,
        *,
        voice: Optional[str] = None,
        language: Optional[str] = None,
        rate: str = "+0%",
        pitch: str = "+0Hz",
    ) -> TTSResult:
        text = (text or "").strip()
        if not text:
            return TTSResult(audio_bytes=b"", voice_used=voice, language=language)

        chosen_voice = voice or self.default_voice

        communicate = edge_tts.Communicate(
            text,
            voice=chosen_voice,
            rate=rate,
            pitch=pitch,
        )

        audio_chunks: list[bytes] = []
        # edge-tts yields audio bytes in chunks
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio_chunks.append(chunk["data"])

        return TTSResult(
            audio_bytes=b"".join(audio_chunks),
            mime_type="audio/wav",
            voice_used=chosen_voice,
            language=language,
        )

