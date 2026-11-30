"""faster-whisper word-level timestamps (CPU int8 via FFmpeg 16kHz f32le PCM)."""
from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

from editor.pipeline.caption_chunker import chunk_captions
from editor.pipeline.spec_schema import WordTimestamp

DEFAULT_MODEL = "small.en"


@lru_cache(maxsize=4)
def _load_model(model_size: str = DEFAULT_MODEL):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install -r editor/requirements.txt"
        ) from exc
    return WhisperModel(model_size, device="cpu", compute_type="int8")


def _decode_pcm(media_path: Path) -> np.ndarray:
    """Decode audio to mono 16kHz float32 via FFmpeg into a NumPy array."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    cmd = [
        ffmpeg, "-v", "error", "-i", str(media_path), "-vn",
        "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"FFmpeg audio decode failed: {result.stderr[-1200:]!r}")
    return np.frombuffer(result.stdout, dtype=np.float32).copy()


def transcribe_words(
    media_path: str | Path,
    model_size: str = DEFAULT_MODEL,
    language: str | None = None,
) -> list[WordTimestamp]:
    """Return word-level timestamps suitable for EditSpec.captions."""
    path = Path(media_path)
    if not path.is_file():
        raise FileNotFoundError(f"Nothing to transcribe at {path}")
    model = _load_model(model_size)
    audio = _decode_pcm(path)
    segments, _info = model.transcribe(
        audio,
        word_timestamps=True,
        language=language or "en",
        vad_filter=True,
        condition_on_previous_text=False,
    )
    words: list[WordTimestamp] = []
    for segment in segments:
        for word in getattr(segment, "words", None) or []:
            text = (word.word or "").strip()
            if text:
                words.append(
                    WordTimestamp(
                        word=text,
                        start=round(float(word.start), 3),
                        end=round(max(float(word.end), float(word.start) + 0.05), 3),
                    )
                )
    return words


def build_caption_chunks(
    words: list[WordTimestamp],
    *,
    target_words: int = 3,
    max_words: int = 4,
    min_hold_sec: float = 0.45,
    max_wps: float = 3.5,
) -> list[dict]:
    """Group word timestamps using the connector-safe, reading-speed-guarded chunker."""
    return chunk_captions(
        words,
        target_words=target_words,
        max_words=max_words,
        min_hold_sec=min_hold_sec,
        max_wps=max_wps,
    )
