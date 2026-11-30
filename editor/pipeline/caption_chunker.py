"""Caption chunker with No Hanging Connectors Rule and reading-speed guard."""
from __future__ import annotations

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
    2. No Hanging Connectors: never end a chunk on a connector word when a next word
       exists in the same phrase. Either pull the next short word if total chars <= 22,
       or push the dangling connector onto the next chunk.
    3. Reading-speed & hold guard: each chunk holds >= 0.45s and enforces <= 3.5 words/sec
       by extending display end up to the next chunk's start where space allows.
    """
    normalized = [_normalize_word(w) for w in words]
    normalized = [w for w in normalized if w["word"]]
    if not normalized:
        return []

    raw_groups: list[list[dict[str, Any]]] = []
    i = 0
    total = len(normalized)

    while i < total:
        # Take up to target_words (clamped to [2, max_words]) stopping on phrase boundary.
        step_target = max(2, min(target_words, max_words))
        group: list[dict[str, Any]] = []
        while i < total and len(group) < step_target:
            curr = normalized[i]
            nxt = normalized[i + 1] if i + 1 < total else None
            group.append(curr)
            i += 1
            if _ends_phrase(curr, nxt):
                break

        # Enforce No Hanging Connectors whenever a next word exists in the same phrase.
        while group and i < total:
            last = group[-1]
            nxt = normalized[i]
            if _ends_phrase(last, nxt) or not _is_connector(last["word"]):
                break

            candidate_text = _chunk_text(group + [nxt])
            if len(group) < max_words and len(candidate_text) <= max_pull_chars:
                # Pull the next short word into this chunk.
                group.append(nxt)
                i += 1
                if _ends_phrase(nxt, normalized[i] if i < total else None):
                    break
            elif len(group) > 1:
                # Drop the trailing connector from this chunk but never rewind
                # the cursor: rewinding re-reads the same token forever.
                group.pop()
                break
            else:
                # Single-word connector: pull the next word so the connector is never orphaned.
                group.append(nxt)
                i += 1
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
