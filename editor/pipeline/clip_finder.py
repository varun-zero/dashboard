"""Transcript-based 'Perfect Clip' segment finder, dead-air jump-cut planner, and hook suggester.

Automatically delegates to the native Rust `ytcc-core` worker (`find_clips`) when compiled,
falling back seamlessly to the identical pure-Python algorithm when unavailable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

from editor.pipeline.spec_schema import CutSegment, WordTimestamp

HOOK_POWER_WORDS: frozenset[str] = frozenset({
    "never", "secret", "mistake", "wrong", "nobody", "everyone", "truth",
    "crazy", "insane", "billion", "million", "thousand", "dollar", "dollars",
    "stopped", "quit", "fired", "killed", "destroyed", "changed", "why", "how",
    "actually", "realized", "worst", "best", "first", "biggest", "weird",
    "shocking", "banned", "illegal",
})

PAYOFF_WORDS: frozenset[str] = frozenset({
    "that's", "thats", "because", "lesson", "rule", "answer", "result",
    "worked", "works", "point", "truth", "changed", "everything", "forever",
    "finally", "always", "never", "why",
})

FILLER_OPENERS: frozenset[str] = frozenset({
    "um", "uh", "so", "and", "but", "well", "like", "yeah", "right", "okay", "ok", "mean",
})

STOPWORDS: frozenset[str] = frozenset({
    "the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "for", "with",
    "at", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "that", "this", "it",
})

_CLEAN_RE = re.compile(r"^[^A-Za-z0-9']+|[^A-Za-z0-9']+$")
_TRIM_EDGE_RE = re.compile(r"^[\"'(),;:]+|[\"'(),;:]+$")


def _try_rust_call(op: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    try:
        from backend.app.services.rust_bridge import call_rust
    except ImportError:
        try:
            from app.services.rust_bridge import call_rust  # type: ignore[no-redef]
        except ImportError:
            return None
    return call_rust(op, payload)


def _clean_token(word: str) -> str:
    return _CLEAN_RE.sub("", (word or "").strip()).lower()


def _ends_sentence(text: str) -> bool:
    trimmed = (text or "").strip()
    return trimmed.endswith((".", "?", "!"))


def _normalize_words(words: Sequence[WordTimestamp | dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in words:
        if isinstance(item, WordTimestamp):
            text = item.word.strip()
            start = float(item.start)
            end = max(float(item.end), start + 0.05)
        else:
            text = str(item.get("word") or "").strip()
            start = float(item.get("start") or 0.0)
            end = max(float(item.get("end") or start + 0.05), start + 0.05)
        if text:
            out.append({"word": text, "start": round(start, 3), "end": round(end, 3)})
    return out


@dataclass
class _Sentence:
    start_idx: int
    end_idx: int
    start: float
    end: float
    text: str


def _split_sentences(words: list[dict[str, Any]]) -> list[_Sentence]:
    if not words:
        return []
    sentences: list[_Sentence] = []
    seg_start = 0
    total = len(words)
    for i, w in enumerate(words):
        is_last = i + 1 == total
        long_pause = (words[i + 1]["start"] - w["end"]) >= 0.65 if not is_last else False
        punct = _ends_sentence(w["word"])
        too_long = (i - seg_start + 1) >= 24 and (w["end"] - words[seg_start]["start"]) >= 8.0
        if is_last or punct or long_pause or too_long:
            text = " ".join(x["word"] for x in words[seg_start : i + 1]).strip()
            if text:
                sentences.append(
                    _Sentence(
                        start_idx=seg_start,
                        end_idx=i,
                        start=words[seg_start]["start"],
                        end=w["end"],
                        text=text,
                    )
                )
            seg_start = i + 1
    return sentences


def suggest_hook_headline(opening_line: str) -> str:
    """Turn a verbatim opening line into a punchy <= 9-word on-screen HookCard headline."""
    raw_tokens = (opening_line or "").split()
    if not raw_tokens:
        return "Watch how this unfolds"

    start = 0
    while start < len(raw_tokens) and _clean_token(raw_tokens[start]) in FILLER_OPENERS:
        start += 1
    if start >= len(raw_tokens):
        start = 0

    picked: list[str] = []
    for tok in raw_tokens[start:]:
        cleaned = _TRIM_EDGE_RE.sub("", tok)
        if not cleaned:
            continue
        picked.append(cleaned)
        if len(picked) >= 8:
            break
        if tok.endswith(("?", "!")) or (tok.endswith(".") and len(picked) >= 4):
            break

    while len(picked) > 3 and _clean_token(picked[-1]) in STOPWORDS:
        picked.pop()

    headline = " ".join(picked).strip()
    if headline:
        headline = headline[0].upper() + headline[1:]
    if len(headline) > 58:
        headline = headline[:58].strip()
    return headline or "Watch how this unfolds"


def build_jump_cut_plan(
    words: Sequence[WordTimestamp | dict[str, Any]],
    window_start: float,
    window_end: float,
    *,
    pause_threshold_sec: float = 0.65,
    punch_in_zoom: float = 1.04,
    min_segment_sec: float = 2.2,
    min_zoom_segment_sec: float = 3.0,
) -> tuple[list[dict[str, float]], float]:
    """Plan smooth dead-air jump cuts with strict minimum segment holds to prevent stutter."""
    norm = _normalize_words(words)
    window_words = [
        w for w in norm if w["end"] > window_start - 0.05 and w["start"] < window_end + 0.05
    ]
    if not window_words:
        seg = {
            "start": round(max(0.0, window_start), 3),
            "end": round(max(window_start + 0.5, window_end), 3),
            "zoom": 1.0,
        }
        return [seg], round(seg["end"] - seg["start"], 3)

    pad_lead = 0.08  # 80ms lead-in so words are never clipped mid-syllable
    pad_tail = 0.10  # 100ms breath tail after the spoken phrase
    min_seg = max(1.2, float(min_segment_sec))
    raw_segments: list[list[float]] = []
    cur_start = max(0.0, window_start, window_words[0]["start"] - pad_lead)
    cur_end = min(window_end, window_words[0]["end"] + pad_tail)

    for prev, nxt in zip(window_words, window_words[1:]):
        gap = nxt["start"] - prev["end"]
        if gap >= pause_threshold_sec:
            cut_end = min(window_end, prev["end"] + pad_tail)
            if cut_end - cur_start >= min_seg:
                raw_segments.append([cur_start, cut_end])
                cur_start = max(cut_end + 0.02, nxt["start"] - pad_lead)
        cur_end = min(window_end, nxt["end"] + pad_tail)

    if cur_end - cur_start >= 0.45:
        raw_segments.append([cur_start, cur_end])
    if not raw_segments:
        raw_segments.append([max(0.0, window_start), window_end])

    merged: list[list[float]] = []
    for s, e in raw_segments:
        if merged and (e - s) < min_seg and (s - merged[-1][1]) <= 1.5:
            merged[-1][1] = e
        else:
            merged.append([s, e])

    safe_zoom = max(1.0, min(1.08, float(punch_in_zoom)))
    cuts: list[dict[str, float]] = []
    total_dur = 0.0
    for idx, (s, e) in enumerate(merged):
        dur = max(0.2, e - s)
        zoom = round(safe_zoom, 2) if (idx % 2 == 1 and dur >= min_zoom_segment_sec and safe_zoom > 1.001) else 1.0
        total_dur += dur
        cuts.append({"start": round(s, 3), "end": round(e, 3), "zoom": zoom})
    return cuts, round(total_dur, 3)


def _score_window(
    words: list[dict[str, Any]],
    sentences: list[_Sentence],
    s_start: int,
    s_end: int,
    *,
    target_duration_sec: float,
    pause_threshold_sec: float,
    punch_in_zoom: float,
) -> dict[str, Any]:
    first_sent = sentences[s_start]
    last_sent = sentences[s_end]
    w_slice = words[first_sent.start_idx : last_sent.end_idx + 1]
    start = first_sent.start
    end = last_sent.end
    duration = max(0.1, end - start)
    word_count = float(len(w_slice))
    wps = word_count / duration

    dead_air = sum(
        nxt["start"] - prev["end"]
        for prev, nxt in zip(w_slice, w_slice[1:])
        if (nxt["start"] - prev["end"]) >= 0.45
    )
    dead_air_ratio = max(0.0, min(1.0, dead_air / duration))
    reasons: list[str] = []

    # 1. Opening Hook Punch (0..30)
    opening_text = first_sent.text
    opening_lower = opening_text.lower()
    hook_pts = 10.0
    if w_slice:
        first_clean = _clean_token(w_slice[0]["word"])
        hook_pts += -5.0 if first_clean in FILLER_OPENERS else 4.0
    if "?" in opening_text:
        hook_pts += 6.0
        reasons.append("Curiosity question opener")
    if any(ch.isdigit() for ch in opening_text) or "$" in opening_text or "%" in opening_text:
        hook_pts += 6.0
        reasons.append("Concrete number in hook")
    power_hits = sum(1 for tok in opening_lower.split() if _clean_token(tok) in HOOK_POWER_WORDS)
    if power_hits > 0:
        hook_pts += min(9.0, power_hits * 4.5)
        reasons.append("High-contrast opening language")
    hook_pts = max(0.0, min(30.0, hook_pts))

    # 2. Pacing & Energy (0..22)
    if 2.6 <= wps <= 4.0:
        pacing_pts = 22.0
        reasons.append(f"Crisp {wps:.1f} WPS delivery")
    elif 2.1 <= wps <= 4.5:
        pacing_pts = 16.0
    elif 1.7 <= wps <= 5.0:
        pacing_pts = 10.0
    else:
        pacing_pts = 4.0

    # 3. Dead-Air Tightness (0..15)
    tightness_pts = max(0.0, min(1.0, 1.0 - dead_air_ratio * 2.5)) * 15.0

    # 4. Duration Sweet Spot (0..15)
    if 26.0 <= duration <= 45.0:
        duration_pts = 15.0
    else:
        duration_pts = max(4.0, min(15.0, 15.0 - abs(duration - target_duration_sec) * 0.45))

    # 5. Payoff & Resolution Arc (0..18)
    payoff_pts = 6.0
    if _ends_sentence(last_sent.text):
        payoff_pts += 5.0
    payoff_hits = sum(1 for tok in last_sent.text.lower().split() if _clean_token(tok) in PAYOFF_WORDS)
    if payoff_hits > 0:
        payoff_pts += min(7.0, payoff_hits * 3.5)
        reasons.append("Clean closing payoff")
    unique_tokens = {
        tok for w in w_slice if len(tok := _clean_token(w["word"])) >= 4
    }
    if len(unique_tokens) / max(1.0, word_count) >= 0.45:
        payoff_pts += 2.0
    payoff_pts = max(0.0, min(18.0, payoff_pts))

    total_score = max(0.0, min(100.0, hook_pts + pacing_pts + tightness_pts + duration_pts + payoff_pts))

    cuts, trimmed_duration_sec = build_jump_cut_plan(
        w_slice,
        start,
        end,
        pause_threshold_sec=pause_threshold_sec,
        punch_in_zoom=punch_in_zoom,
    )
    if len(cuts) > 1:
        saved = max(0.0, duration - trimmed_duration_sec)
        if saved >= 0.8:
            reasons.append(f"Trims {saved:.1f}s dead air ({len(cuts)} jump cuts)")

    return {
        "start": round(start, 3),
        "end": round(end, 3),
        "duration_sec": round(duration, 2),
        "score": round(total_score, 1),
        "wps": round(wps, 2),
        "dead_air_ratio": round(dead_air_ratio, 3),
        "opening_line": opening_text,
        "suggested_hook": suggest_hook_headline(opening_text),
        "reasons": reasons[:4],
        "cuts": cuts,
        "trimmed_duration_sec": trimmed_duration_sec,
    }


def find_best_clips(
    words: Sequence[WordTimestamp | dict[str, Any]],
    *,
    min_duration_sec: float = 22.0,
    max_duration_sec: float = 55.0,
    target_duration_sec: float = 36.0,
    top_k: int = 5,
    min_gap_sec: float = 8.0,
    pause_threshold_sec: float = 0.55,
    punch_in_zoom: float = 1.06,
) -> dict[str, Any]:
    """Score sentence-bounded transcript windows and return top non-overlapping Shorts clip candidates."""
    norm = _normalize_words(words)
    if len(norm) < 8:
        return {"candidates": [], "total_windows_scored": 0}

    rust_res = _try_rust_call(
        "find_clips",
        {
            "words": norm,
            "min_duration_sec": min_duration_sec,
            "max_duration_sec": max_duration_sec,
            "target_duration_sec": target_duration_sec,
            "top_k": top_k,
            "min_gap_sec": min_gap_sec,
            "pause_threshold_sec": pause_threshold_sec,
            "punch_in_zoom": punch_in_zoom,
        },
    )
    if rust_res is not None and isinstance(rust_res.get("candidates"), list):
        return rust_res

    sentences = _split_sentences(norm)
    if not sentences:
        return {"candidates": [], "total_windows_scored": 0}

    min_dur = max(10.0, float(min_duration_sec))
    max_dur = max(min_dur + 5.0, float(max_duration_sec))
    all_scored: list[dict[str, Any]] = []

    for i, s_i in enumerate(sentences):
        for j in range(i, len(sentences)):
            dur = sentences[j].end - s_i.start
            if dur < min_dur:
                continue
            if dur > max_dur:
                break
            all_scored.append(
                _score_window(
                    norm,
                    sentences,
                    i,
                    j,
                    target_duration_sec=target_duration_sec,
                    pause_threshold_sec=pause_threshold_sec,
                    punch_in_zoom=punch_in_zoom,
                )
            )

    all_scored.sort(key=lambda c: (-c["score"], c["start"]))
    picked: list[dict[str, Any]] = []
    for cand in all_scored:
        if len(picked) >= top_k:
            break
        overlaps = any(
            max(0.0, min(cand["end"], p["end"]) - max(cand["start"], p["start"])) > 4.0
            or abs(cand["start"] - p["start"]) < min_gap_sec
            for p in picked
        )
        if not overlaps:
            picked.append(cand)

    return {
        "candidates": picked,
        "total_windows_scored": len(all_scored),
    }


def cuts_to_segments(cuts: Sequence[dict[str, Any]]) -> list[CutSegment]:
    """Convert raw clip_finder jump-cut dicts into validated EditSpec CutSegment models."""
    return [
        CutSegment(
            start_sec=float(c.get("start", c.get("start_sec", 0.0))),
            end_sec=float(c.get("end", c.get("end_sec", 0.0))),
            zoom=float(c.get("zoom", 1.0)),
        )
        for c in cuts
        if float(c.get("end", c.get("end_sec", 0.0))) > float(c.get("start", c.get("start_sec", 0.0)))
    ]
