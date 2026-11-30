"""Caption chunker with No Hanging Connectors Rule and reading-speed guard."""
from __future__ import annotations

from collections import deque
import re
from typing import Any, Sequence

from editor.pipeline.spec_schema import WordTimestamp

HANGING_CONNECTORS: frozenset[str] = frozenset({
    "the",
    "a",
    "an",
    "and",
    "but",
    "or",
    "to",
    "of",
    "in",
    "for",
    "with",
    "on",
    "at",
    "is",
    "are",
})

PHRASE_GAP_SEC = 0.65
SENTENCE_END_RE = re.compile(r"[.!?]+[\"')\]]*$")


def _try_rust_chunk_captions(payload: dict[str, Any]) -> list[dict[str, Any]] | None:
    try:
        from backend.app.services.rust_bridge import call_rust
    except ImportError:
        try:
            from app.services.rust_bridge import call_rust  # type: ignore[no-redef]
        except ImportError:
            return None
    res = call_rust("chunk_captions", payload)
    if isinstance(res, dict) and isinstance(res.get("chunks"), list):
        return res["chunks"]
    return None


def _clean_token(word: str) -> str:
    return re.sub(r"^[^A-Za-z0-9']+|[^A-Za-z0-9']+$", "", (word or "").strip()).lower()


def _is_connector(word: str) -> bool:
    return _clean_token(word) in HANGING_CONNECTORS


def _ends_phrase(word_dict: dict[str, Any], next_word_dict: dict[str, Any] | None) -> bool:
    if next_word_dict is None:
        return True
    if SENTENCE_END_RE.search(word_dict["word"]):
        return True
    gap = float(next_word_dict["start"]) - float(word_dict["end"])
    return gap > PHRASE_GAP_SEC


def _normalize_word(item: WordTimestamp | dict[str, Any]) -> dict[str, Any]:
    if isinstance(item, WordTimestamp):
        text = item.word.strip()
        start = float(item.start)
        end = max(float(item.end), start + 0.05)
    else:
        text = str(item.get("word") or "").strip()
        start = float(item.get("start") or 0.0)
        end = max(float(item.get("end") or start + 0.05), start + 0.05)
    return {"word": text, "start": round(start, 3), "end": round(end, 3)}


def _chunk_text(words: list[dict[str, Any]]) -> str:
    return " ".join(w["word"] for w in words).strip()


def chunk_captions(
    words: Sequence[WordTimestamp | dict[str, Any]],
    *,
    target_words: int = 3,
    max_words: int = 4,
    min_hold_sec: float = 0.45,
    max_wps: float = 3.5,
    max_pull_chars: int = 22,
) -> list[dict[str, Any]]:
    """Group word-level timestamps into readable 2-4 word chunks without hanging connectors.

    Rules enforced:
    1. 2-4 words per chunk (default target 3, capped at max_words=4 unless pulling a
       short word resolves a hanging connector within max_pull_chars).
    2. No Hanging Connectors with zero spoken-word loss: never end a chunk on a
       connector word when a next word exists in the same phrase. Either pull the next
       short word if total chars <= 22, or push the dangling connector onto `pending`
       so the very next chunk opens with it.
    3. Reading-speed & hold guard: each chunk holds >= 0.45s and enforces <= 3.5 words/sec
       by extending display end up to the next chunk's start where space allows.
    """
    normalized = [_normalize_word(w) for w in words]
    normalized = [w for w in normalized if w["word"]]
    if not normalized:
        return []

    rust_chunks = _try_rust_chunk_captions(
        {
            "words": normalized,
            "target_words": target_words,
            "max_words": max_words,
            "min_hold_sec": min_hold_sec,
            "max_wps": max_wps,
            "max_pull_chars": max_pull_chars,
        }
    )
    if rust_chunks is not None:
        return rust_chunks

    raw_groups: list[list[dict[str, Any]]] = []
    pending: deque[dict[str, Any]] = deque()
    i = 0
    total = len(normalized)
    step_target = max(2, min(target_words, max_words))

    while i < total or pending:
        group: list[dict[str, Any]] = []
        while len(group) < step_target:
            if pending:
                curr = pending.popleft()
                nxt = pending[0] if pending else (normalized[i] if i < total else None)
                group.append(curr)
                if _ends_phrase(curr, nxt):
                    break
            elif i < total:
                curr = normalized[i]
                i += 1
                nxt = normalized[i] if i < total else None
                group.append(curr)
                if _ends_phrase(curr, nxt):
                    break
            else:
                break

        # Enforce No Hanging Connectors without ever deleting a spoken word.
        while group:
            last = group[-1]
            nxt = pending[0] if pending else (normalized[i] if i < total else None)
            if nxt is None or _ends_phrase(last, nxt) or not _is_connector(last["word"]):
                break

            candidate_text = _chunk_text(group + [nxt])
            if len(group) < max_words and len(candidate_text) <= max_pull_chars:
                if pending:
                    pulled = pending.popleft()
                else:
                    pulled = normalized[i]
                    i += 1
                after = pending[0] if pending else (normalized[i] if i < total else None)
                group.append(pulled)
                if _ends_phrase(pulled, after):
                    break
            elif len(group) > 1:
                # Push the trailing connector onto pending so the next chunk starts with it.
                pending.appendleft(group.pop())
                break
            else:
                # Single-word connector: pull the next word so it is never orphaned.
                if pending:
                    pulled = pending.popleft()
                else:
                    pulled = normalized[i]
                    i += 1
                group.append(pulled)
                break

        if group:
            raw_groups.append(group)

    # Second pass: verify timing, min hold (>= 0.45s), and <= 3.5 words/sec guard.
    chunks: list[dict[str, Any]] = []
    for idx, group in enumerate(raw_groups):
        start = float(group[0]["start"])
        natural_end = float(group[-1]["end"])
        needed_for_wps = len(group) / max(max_wps, 0.5)
        desired_end = max(natural_end, start + min_hold_sec, start + needed_for_wps)

        if idx + 1 < len(raw_groups):
            next_start = float(raw_groups[idx + 1][0]["start"])
            # Never overlap the next chunk; leave a tiny 0.01s breath if space exists.
            if next_start > start + 0.15:
                end = min(desired_end, max(natural_end, next_start - 0.01))
            else:
                end = max(natural_end, start + 0.15)
        else:
            end = desired_end

        end = round(max(end, start + 0.15), 3)
        duration = max(end - start, 0.05)
        chunks.append(
            {
                "start": round(start, 3),
                "end": end,
                "text": _chunk_text(group),
                "word_count": len(group),
                "words_per_sec": round(len(group) / duration, 2),
                "words": group,
            }
        )

    return chunks
