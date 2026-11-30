"""Three-document per-channel memory helpers (Hook Bank, Content Map, Lessons)."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Channel, ChannelLesson, ClipQueue, ContentMap, HookBank, OutlierLead
from app.schemas import HookShapePatternOut

GENERIC_TAGS = frozenset({
    "shorts",
    "short",
    "youtubeshort",
    "youtubeshorts",
    "viral",
    "trending",
    "fyp",
    "foryou",
    "reels",
    "tiktok",
    "youtube",
    "clip",
    "clips",
})

NUMERIC_CLAIM_RE = re.compile(
    r"(?:\$\s?\d+(?:[.,]\d+)?(?:\s?[kmbKMB])?|\b\d+(?:[.,]\d+)?\s?(?:%|x\b|GB\b|TB\b|MB\b|ms\b|M\b|B\b|K\b))",
    re.IGNORECASE,
)


def normalize_topic(topic: str) -> str:
    return re.sub(r"\s+", " ", (topic or "").strip()).lower()


def clean_topic_display(topic: str) -> str:
    return re.sub(r"\s+", " ", (topic or "").strip())[:200]


def infer_engine_for_channel(channel: Channel | None) -> str:
    slug = (channel.slug if channel else "").lower()
    niche = (channel.niche_category if channel else "").lower()
    if "byte" in slug or "tech" in niche or "ai" in niche:
        return "hyperframes"
    return "remotion"


def derive_theme_for_lead(lead: OutlierLead, channel: Channel | None) -> str:
    try:
        tags = json.loads(lead.hashtags_json or "[]")
    except (ValueError, TypeError):
        tags = []
    if isinstance(tags, list):
        for raw in tags:
            cleaned = re.sub(r"^#+", "", str(raw or "").strip())
            if cleaned and cleaned.lower() not in GENERIC_TAGS:
                return cleaned.replace("_", " ").title()[:80]
    if channel and channel.niche_category:
        return channel.niche_category.strip()[:80]
    return "General"


def extract_first_spoken_line(lead: OutlierLead) -> str:
    """Return the exact verbatim opening spoken line if present; never reword it."""
    raw = (lead.transcript_or_notes or "").strip()
    if not raw:
        return ""
    # Take first non-empty line verbatim without altering wording.
    for line in raw.splitlines():
        candidate = line.strip()
        if candidate:
            return candidate
    return ""


def extract_hook_shape(lead: OutlierLead) -> str:
    raw = (lead.hook_breakdown or "").strip()
    if not raw:
        return ""
    first_line = raw.splitlines()[0].strip()
    return first_line[:160]


def upsert_content_map_topic(
    db: Session,
    channel_id: int,
    topic: str,
    *,
    theme: str = "General",
    status: str = "worked_for_others",
    outlier_count: int = 1,
    best_hook_shape: str = "",
    recommended_engine: str = "remotion",
    last_clip_id: int | None = None,
    notes: str = "",
    increment_outliers: bool = False,
) -> ContentMap:
    """Case-insensitive upsert on (channel_id, lower(trim(topic)))."""
    display_topic = clean_topic_display(topic)
    norm_key = display_topic.lower()
    existing = db.scalar(
        select(ContentMap).where(
            ContentMap.channel_id == channel_id,
            func.lower(func.trim(ContentMap.topic)) == norm_key,
        )
    )
    now = datetime.utcnow()
    if existing is not None:
        if theme and (existing.theme == "General" or theme != "General"):
            existing.theme = theme[:80]
        if status:
            existing.status = status
        if increment_outliers:
            existing.outlier_count = max(1, int(existing.outlier_count or 0) + 1)
        elif outlier_count > existing.outlier_count:
            existing.outlier_count = outlier_count
        if best_hook_shape:
            existing.best_hook_shape = best_hook_shape[:160]
        if recommended_engine:
            existing.recommended_engine = recommended_engine
        if last_clip_id is not None:
            existing.last_clip_id = last_clip_id
        if notes:
            existing.notes = notes
        existing.updated_at = now
        return existing

    row = ContentMap(
        channel_id=channel_id,
        theme=(theme or "General")[:80],
        topic=display_topic,
        status=status,
        outlier_count=max(1, int(outlier_count)),
        best_hook_shape=(best_hook_shape or "")[:160],
        recommended_engine=recommended_engine or "remotion",
        last_clip_id=last_clip_id,
        notes=notes or "",
        updated_at=now,
    )
    db.add(row)
    return row


def capture_lead_promotion_memory(
    db: Session,
    lead: OutlierLead,
    clip: ClipQueue,
    channel: Channel | None,
) -> dict[str, int | None]:
    """Auto-capture content_map + draft hook_bank entries when promoting a lead.

    Designed to never fail lead promotion even if lead metadata is sparse.
    """
    topic_label = clean_topic_display(lead.source_title or clip.title or f"Lead #{lead.id}")
    theme = derive_theme_for_lead(lead, channel)
    hook_shape = extract_hook_shape(lead)
    recommended_engine = infer_engine_for_channel(channel)

    content_row = upsert_content_map_topic(
        db,
        lead.channel_id,
        topic_label,
        theme=theme,
        status="in_progress",
        best_hook_shape=hook_shape,
        recommended_engine=recommended_engine,
        last_clip_id=clip.id,
        notes=(lead.hook_breakdown or "").strip(),
        increment_outliers=False,
    )

    hook_id: int | None = None
    existing_hook = db.scalar(
        select(HookBank).where(
            HookBank.channel_id == lead.channel_id,
            HookBank.lead_id == lead.id,
        )
    )
    if existing_hook is None:
        first_line = extract_first_spoken_line(lead)
        on_screen = (lead.source_title or "")[:200]
        if first_line or on_screen or lead.source_url:
            hook_row = HookBank(
                channel_id=lead.channel_id,
                lead_id=lead.id,
                clip_id=clip.id,
                source_url=(lead.source_url or "")[:500],
                first_spoken_line=first_line,
                on_screen_hook=on_screen,
                hook_shape=hook_shape,
                format_type="talking_head",
                duration_sec=float(lead.duration_sec or 0.0),
                views=int(lead.views or 0),
                outlier_ratio=float(lead.outlier_ratio or 0.0),
                is_own_hit=False,
            )
            db.add(hook_row)
            db.flush()
            hook_id = hook_row.id
    else:
        if existing_hook.clip_id is None:
            existing_hook.clip_id = clip.id
        hook_id = existing_hook.id

    db.flush()
    return {"content_map_id": content_row.id, "hook_bank_id": hook_id}


def compute_top_hook_shapes(
    db: Session,
    channel_id: int,
    *,
    limit: int = 3,
) -> list[HookShapePatternOut]:
    """Return top recurring hook_shape patterns with counts + 1 verbatim example each."""
    rows = db.scalars(
        select(HookBank)
        .where(HookBank.channel_id == channel_id)
        .order_by(HookBank.outlier_ratio.desc(), HookBank.views.desc(), HookBank.id.desc())
    ).all()

    grouped: dict[str, list[HookBank]] = defaultdict(list)
    for row in rows:
        shape = (row.hook_shape or "").strip()
        if not shape:
            continue
        grouped[shape.lower()].append(row)

    patterns: list[HookShapePatternOut] = []
    for _norm, items in grouped.items():
        # Highest outlier_ratio row provides the canonical example.
        best = max(items, key=lambda r: (r.outlier_ratio or 0.0, r.views or 0, r.id))
        avg_ratio = round(
            sum(float(r.outlier_ratio or 0.0) for r in items) / max(len(items), 1), 2
        )
        own_hits = sum(1 for r in items if r.is_own_hit)
        patterns.append(
            HookShapePatternOut(
                hook_shape=best.hook_shape.strip(),
                count=len(items),
                own_hits=own_hits,
                avg_outlier_ratio=avg_ratio,
                example_first_spoken_line=best.first_spoken_line or "",
                example_on_screen_hook=best.on_screen_hook or "",
            )
        )

    patterns.sort(key=lambda p: (p.count, p.avg_outlier_ratio, p.own_hits), reverse=True)
    return patterns[:limit]


def get_active_memory_for_gemini(db: Session, channel_id: int) -> dict:
    """Fetch top 5 approved lessons ONLY (never pending/rejected) + top 3 hook shapes."""
    approved_lessons = db.scalars(
        select(ChannelLesson)
        .where(
            ChannelLesson.channel_id == channel_id,
            ChannelLesson.status == "approved",
        )
        .order_by(ChannelLesson.approved_at.desc(), ChannelLesson.id.desc())
        .limit(5)
    ).all()

    top_shapes = compute_top_hook_shapes(db, channel_id, limit=3)

    return {
        "approved_lessons": [
            {
                "id": lesson.id,
                "lesson_text": lesson.lesson_text,
                "confidence": lesson.confidence,
                "evidence_count": lesson.evidence_count,
            }
            for lesson in approved_lessons
        ],
        "top_hook_shapes": [
            {
                "hook_shape": shape.hook_shape,
                "count": shape.count,
                "example": shape.example_first_spoken_line or shape.example_on_screen_hook,
            }
            for shape in top_shapes
        ],
    }


def detect_unbacked_claim_warnings(
    channel_slug: str,
    text_blocks: Sequence[str],
    fact_sources: Sequence[dict] | None = None,
) -> list[str]:
    """Flag numeric metric claims on bytecutsfm when no fact_sources are linked."""
    if (channel_slug or "").strip().lower() != "bytecutsfm":
        return []
    if fact_sources and len(fact_sources) > 0:
        return []
    warnings: list[str] = []
    seen: set[str] = set()
    for block in text_blocks:
        if not block:
            continue
        for match in NUMERIC_CLAIM_RE.finditer(block):
            token = match.group(0).strip()
            key = token.lower()
            if key not in seen:
                seen.add(key)
                warnings.append(
                    f"UNBACKED_CLAIM: Numeric metric '{token}' on bytecutsfm has no linked fact_sources entry."
                )
    return warnings
