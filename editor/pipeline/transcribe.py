"""faster-whisper word-level timestamps with CUDA auto-detect / CPU int8 fallback."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from editor.pipeline.caption_chunker import chunk_captions
from editor.pipeline.spec_schema import WordTimestamp


@lru_cache(maxsize=4)
def _load_model(model_size: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install -r editor/requirements.txt"
        ) from exc

    try:
        return WhisperModel(model_size, device="cuda", compute_type="float16")
    except Exception:
        return WhisperModel(model_size, device="cpu", compute_type="int8")


def transcribe_words(
    media_path: str | Path,
    model_size: str = "base",
    language: str | None = None,
) -> list[WordTimestamp]:
    """Return word-level timestamps suitable for EditSpec.captions."""
    path = Path(media_path)
    if not path.is_file():
        raise FileNotFoundError(f"Nothing to transcribe at {path}")
    model = _load_model(model_size)
    segments, _info = model.transcribe(
        str(path),
        word_timestamps=True,
        language=language,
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
