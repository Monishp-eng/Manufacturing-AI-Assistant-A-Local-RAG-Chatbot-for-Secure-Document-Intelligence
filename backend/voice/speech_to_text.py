from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Optional

from faster_whisper import WhisperModel

from backend.voice.audio_processor import AudioProcessor


class SpeechToText:
    def __init__(
        self,
        *,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._model: WhisperModel | None = None

    def _get_model(self) -> WhisperModel:
        if self._model is None:
            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
            )
        return self._model

    async def transcribe(
        self,
        audio_bytes: bytes,
        original_filename: str,
        *,
        language: Optional[str] = None,
        push_to_talk: bool = False,
        task: str = "transcribe",
    ) -> dict:
        # Preprocess audio (normalize to 16kHz mono WAV)
        with tempfile.TemporaryDirectory(prefix="stt_") as tmpdir:
            tmp_path = Path(tmpdir)
            processor = AudioProcessor(tmp_path)
            processed = await processor.to_wav_16khz_mono(
                audio_bytes,
                original_filename,
                push_to_talk=push_to_talk,
                max_duration_seconds=8.0 if push_to_talk else 25.0,
            )

            model = self._get_model()

            # faster-whisper is sync; run in thread to avoid blocking event loop
            def _run() -> dict:
                segments, info = model.transcribe(
                    str(processed.wav_path),
                    language=language,
                    task=task,
                    vad_filter=push_to_talk,
                    beam_size=5,
                    temperature=0.0,
                )
                text = " ".join((seg.text or "").strip() for seg in segments).strip()
                language_detected = getattr(info, "language", None)
                return {
                    "transcript": text,
                    "language": language_detected,
                }

            return await asyncio.to_thread(_run)

