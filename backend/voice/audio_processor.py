from __future__ import annotations

import asyncio
import io
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class AudioPreprocessResult:
    wav_path: Path
    sample_rate: int = 16000


class AudioProcessor:
    """Audio preprocessing for robust STT.

    Notes:
    - Browser MediaRecorder often sends webm/ogg. We normalize to 16kHz mono WAV.
    - If ffmpeg is not available, we fall back to writing the input bytes as-is
      and let faster-whisper try to decode (may fail depending on codec).
    """

    def __init__(self, tmp_dir: Path) -> None:
        self.tmp_dir = tmp_dir
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    def _has_ffmpeg(self) -> bool:
        from shutil import which

        return which("ffmpeg") is not None

    async def to_wav_16khz_mono(
        self,
        audio_bytes: bytes,
        original_filename: str,
        *,
        push_to_talk: bool = False,
        max_duration_seconds: Optional[float] = 25.0,
    ) -> AudioPreprocessResult:
        # Write input to temp
        suffix = Path(original_filename).suffix
        suffix = suffix if suffix else ".webm"

        in_path = self.tmp_dir / f"input_{os.urandom(8).hex()}{suffix}"
        out_path = self.tmp_dir / f"audio_{os.urandom(8).hex()}.wav"
        in_path.write_bytes(audio_bytes)

        if not self._has_ffmpeg():
            # Best-effort fallback
            # Try to just rename/copy if WAV already.
            if suffix.lower() in {".wav"}:
                out_path.write_bytes(audio_bytes)
                return AudioPreprocessResult(wav_path=out_path, sample_rate=16000)

            # No transcoding possible
            # Write as-is to wav path (likely not valid); downstream may fail.
            out_path.write_bytes(audio_bytes)
            return AudioPreprocessResult(wav_path=out_path, sample_rate=16000)

        # Use ffmpeg for robust resample/mono conversion.
        # Push-to-talk: favor shorter clips by trimming leading/trailing silence.
        # Noise handling: lightweight highpass/lowpass + silence trim.
        # (True denoise would require heavier pipelines; this keeps it portable.)
        silence_trim = ""
        if push_to_talk:
            # remove leading/trailing silence (aggressive)
            silence_trim = ",silenceremove=start_periods=1:start_duration=0.1:start_threshold=0.02:d=1.0"

        # If max duration is set, we also cap using -t.
        t_arg = []
        if max_duration_seconds:
            t_arg = ["-t", str(max_duration_seconds)]

        cmd = [
            "ffmpeg",
            "-y",
            *t_arg,
            "-i",
            str(in_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-vn",
            # bandpass/denoise-lite
            "-af",
            f"highpass=f=80,lowpass=f=7600{silence_trim}",
            str(out_path),
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            # Cleanup and raise
            try:
                in_path.unlink(missing_ok=True)  # type: ignore[call-arg]
            except Exception:
                pass
            raise RuntimeError(f"ffmpeg failed to preprocess audio: {stderr.decode(errors='ignore')}")

        return AudioPreprocessResult(wav_path=out_path, sample_rate=16000)

