"""Per-channel three-document memory API (/api/memory)."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Channel, ChannelLesson, ClipQueue, ContentMap, HookBank, OutlierLead
from app.schemas import (
    ActionOut,
    ChannelLessonCreate,
    ChannelLessonOut,
    ContentMapCreate,
    ContentMapOut,
    ContentMapThemeGroupOut,
    ContentMapUpdate,
    HookBankCreate,
    HookBankOut,
    MemorySummaryOut,
)
from app.services.memory import (
    clean_topic_display,
    compute_top_hook_shapes,
    upsert_content_map_topic,
)

router = APIRouter(prefix="/api/memory", tags=["memory"])


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


@router.get("/{channel_id}/summary", response_model=MemorySummaryOut)
def get_memory_summary(
    channel_id: int,
    search: str | None = None,
    format_type: str | None = None,
    own_hits_only: bool = False,
    topic_status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    channel = _get_channel(db, channel_id)

    # 1. Hook Bank (filterable + paginated)
    hook_query = select(HookBank).where(HookBank.channel_id == channel_id)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        hook_query = hook_query.where(
            HookBank.first_spoken_line.ilike(needle)
            | HookBank.on_screen_hook.ilike(needle)
            | HookBank.hook_shape.ilike(needle)
            | HookBank.source_url.ilike(needle)
        )
    if format_type and format_type.strip():
        hook_query = hook_query.where(HookBank.format_type == format_type.strip())
    if own_hits_only:
        hook_query = hook_query.where(HookBank.is_own_hit.is_(True))

    hook_bank_total = db.scalar(
        select(func.count()).select_from(hook_query.subquery())
    ) or 0
    hook_rows = db.scalars(
        hook_query.order_by(HookBank.outlier_ratio.desc(), HookBank.views.desc(), HookBank.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    top_shapes = compute_top_hook_shapes(db, channel_id, limit=3)

    # 2. Content Map grouped by theme + status counts
    all_topics = db.scalars(
        select(ContentMap)
        .where(ContentMap.channel_id == channel_id)
        .order_by(ContentMap.theme.asc(), ContentMap.outlier_count.desc(), ContentMap.updated_at.desc())
    ).all()

    status_counts: dict[str, int] = {
        "worked_for_others": 0,
        "in_progress": 0,
        "made_by_you": 0,
        "skip": 0,
    }
    grouped_topics: dict[str, list[ContentMapOut]] = defaultdict(list)
    for row in all_topics:
        status_counts[row.status] = status_counts.get(row.status, 0) + 1
        if topic_status and topic_status != "all" and row.status != topic_status:
            continue
        grouped_topics[row.theme or "General"].append(ContentMapOut.model_validate(row))

    content_map_by_theme = [
        ContentMapThemeGroupOut(theme=theme, topics=items)
        for theme, items in sorted(grouped_topics.items(), key=lambda kv: kv[0].lower())
    ]

    # 3. Lessons split into pending_approval and approved
    pending_lessons = db.scalars(
        select(ChannelLesson)
        .where(
            ChannelLesson.channel_id == channel_id,
            ChannelLesson.status == "pending_approval",
        )
        .order_by(ChannelLesson.created_at.desc(), ChannelLesson.id.desc())
    ).all()
    approved_lessons = db.scalars(
        select(ChannelLesson)
        .where(
            ChannelLesson.channel_id == channel_id,
            ChannelLesson.status == "approved",
        )
        .order_by(ChannelLesson.approved_at.desc(), ChannelLesson.id.desc())
    ).all()
    rejected_count = db.scalar(
        select(func.count(ChannelLesson.id)).where(
            ChannelLesson.channel_id == channel_id,
            ChannelLesson.status == "rejected",
        )
    ) or 0

    return MemorySummaryOut(
        channel=channel,
        top_hook_shapes=top_shapes,
        hook_bank=hook_rows,
        hook_bank_total=int(hook_bank_total),
        content_map_by_theme=content_map_by_theme,
        content_map_status_counts=status_counts,
        lessons_pending=pending_lessons,
        lessons_approved=approved_lessons,
        lessons_rejected_count=int(rejected_count),
    )


@router.post("/hooks", response_model=HookBankOut, status_code=201)
def create_hook(payload: HookBankCreate, db: Session = Depends(get_db)):
    _get_channel(db, payload.channel_id)
    if payload.lead_id is not None and db.get(OutlierLead, payload.lead_id) is None:
        raise HTTPException(status_code=404, detail="Linked outlier lead not found")
    if payload.clip_id is not None and db.get(ClipQueue, payload.clip_id) is None:
        raise HTTPException(status_code=404, detail="Linked clip not found")

    # Preserve first_spoken_line verbatim (never alter opening wording).
    row = HookBank(
        channel_id=payload.channel_id,
        lead_id=payload.lead_id,
        clip_id=payload.clip_id,
        source_url=payload.source_url.strip(),
        first_spoken_line=payload.first_spoken_line,
        on_screen_hook=payload.on_screen_hook.strip(),
        hook_shape=payload.hook_shape.strip(),
        format_type=payload.format_type,
        duration_sec=payload.duration_sec,
        views=payload.views,
        outlier_ratio=payload.outlier_ratio,
        is_own_hit=payload.is_own_hit,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/hooks/{hook_id}", response_model=ActionOut)
def delete_hook(hook_id: int, db: Session = Depends(get_db)):
    row = db.get(HookBank, hook_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Hook Bank entry not found")
    db.delete(row)
    db.commit()
    return ActionOut(ok=True, message="Hook removed.", id=hook_id)


@router.post("/topics", response_model=ContentMapOut, status_code=201)
def create_or_upsert_topic(payload: ContentMapCreate, db: Session = Depends(get_db)):
    _get_channel(db, payload.channel_id)
    if payload.last_clip_id is not None and db.get(ClipQueue, payload.last_clip_id) is None:
        raise HTTPException(status_code=404, detail="Linked clip not found")

    row = upsert_content_map_topic(
        db,
        payload.channel_id,
        payload.topic,
        theme=payload.theme.strip() or "General",
        status=payload.status,
        outlier_count=payload.outlier_count,
        best_hook_shape=payload.best_hook_shape.strip(),
        recommended_engine=payload.recommended_engine,
        last_clip_id=payload.last_clip_id,
        notes=payload.notes.strip(),
    )
    db.commit()
    db.refresh(row)
    return row


@router.patch("/topics/{topic_id}", response_model=ContentMapOut)
def update_topic(topic_id: int, payload: ContentMapUpdate, db: Session = Depends(get_db)):
    row = db.get(ContentMap, topic_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Content Map topic not found")

    data = payload.model_dump(exclude_unset=True)
    if "topic" in data and data["topic"] is not None:
        cleaned = clean_topic_display(data["topic"])
        if not cleaned:
            raise HTTPException(status_code=422, detail="Topic cannot be blank.")
        conflict = db.scalar(
            select(ContentMap).where(
                ContentMap.channel_id == row.channel_id,
                ContentMap.id != row.id,
                func.lower(func.trim(ContentMap.topic)) == cleaned.lower(),
            )
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Topic already exists for this channel.")
        data["topic"] = cleaned

    if "last_clip_id" in data and data["last_clip_id"] is not None:
        if db.get(ClipQueue, data["last_clip_id"]) is None:
            raise HTTPException(status_code=404, detail="Linked clip not found")

    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


@router.post("/lessons", response_model=ChannelLessonOut, status_code=201)
def create_lesson(payload: ChannelLessonCreate, db: Session = Depends(get_db)):
    """Create a channel lesson; ALWAYS starts as pending_approval (human-in-the-loop)."""
    _get_channel(db, payload.channel_id)
    deduped_ids = sorted({int(cid) for cid in payload.evidence_clip_ids if int(cid) > 0})
    evidence_count = max(1, len(deduped_ids)) if deduped_ids else 1
    confidence = "validated" if len(deduped_ids) >= 2 else "hunch"

    row = ChannelLesson(
        channel_id=payload.channel_id,
        lesson_text=payload.lesson_text.strip(),
        evidence_clip_ids_json=json.dumps(deduped_ids),
        evidence_count=evidence_count,
        confidence=confidence,
        status="pending_approval",
        approved_at=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.post("/lessons/{lesson_id}/approve", response_model=ChannelLessonOut)
def approve_lesson(lesson_id: int, db: Session = Depends(get_db)):
    row = db.get(ChannelLesson, lesson_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Channel lesson not found")
    row.status = "approved"
    row.approved_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


@router.post("/lessons/{lesson_id}/reject", response_model=ChannelLessonOut)
def reject_lesson(lesson_id: int, db: Session = Depends(get_db)):
    row = db.get(ChannelLesson, lesson_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Channel lesson not found")
    row.status = "rejected"
    row.approved_at = None
    db.commit()
    db.refresh(row)
    return row
