from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models import Channel, ClipQueue, OutlierLead
from app.schemas import (
    ActionOut,
    BulkDismissRequest,
    InspectRequest,
    LeadOut,
    LeadSortBy,
    LeadUpdate,
    ScanJobOut,
    ScanRequest,
)
from app.services.discovery_library import get_discovery_library_payload
from app.services.memory import capture_lead_promotion_memory
from app.services.research import (
    inspect_single_youtube_url,
    load_existing_video_ids,
    normalize_hashtag,
    persist_scan_results,
    run_discovery_pipeline,
    scan_registry,
    upsert_lead_record,
    validate_scan_request,
    validate_youtube_url,
)
from app.services.rust_bridge import get_rust_backend_mode, is_rust_core_available

router = APIRouter(prefix="/api/research", tags=["research"])
UTC = timezone.utc


@router.get("/library")
def get_research_library():
    """Curated Famous Podcasts, Hashtag Packs, and Watchlist Packs library."""
    return get_discovery_library_payload(
        rust_core_active=is_rust_core_available(),
        rust_core_mode=get_rust_backend_mode(),
    )


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _ensure_channel_exists(channel_id: int) -> None:
    """Short-lived read check so network routes never hold a DB session open."""
    db = SessionLocal()
    try:
        _get_channel(db, channel_id)
    finally:
        db.close()


def _get_lead(db: Session, lead_id: int) -> OutlierLead:
    lead = db.get(OutlierLead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Outlier lead not found")
    return lead


@router.get("/leads", response_model=list[LeadOut])
def list_leads(
    channel_id: int | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: LeadSortBy = "velocity",
    shorts_only: bool = False,
    min_views: int | None = Query(default=None, ge=0),
    max_age_days: int | None = Query(default=None, ge=1, le=3650),
    hashtag: str | None = None,
    search: str | None = None,
    limit: int = Query(default=250, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = select(OutlierLead)
    if channel_id is not None:
        query = query.where(OutlierLead.channel_id == channel_id)
    if status_filter:
        query = query.where(OutlierLead.status == status_filter)
    if shorts_only:
        query = query.where(OutlierLead.is_short.is_(True))
    if min_views is not None:
        query = query.where(OutlierLead.views >= min_views)
    if max_age_days is not None:
        cutoff = (datetime.now(UTC) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
        query = query.where(OutlierLead.upload_date >= cutoff)
    if hashtag:
        norm_tag = normalize_hashtag(hashtag)
        if norm_tag:
            query = query.where(OutlierLead.hashtags_json.ilike(f'%"{norm_tag}"%'))
    if search and search.strip():
        needle = f"%{search.strip()}%"
        query = query.where(
            OutlierLead.source_title.ilike(needle)
            | OutlierLead.creator_name.ilike(needle)
            | OutlierLead.hashtags_json.ilike(needle)
        )

    if sort_by == "clip_score":
        query = query.order_by(OutlierLead.clip_score.desc(), OutlierLead.views_per_day.desc(), OutlierLead.id.desc())
    elif sort_by == "outlier_ratio":
        query = query.order_by(OutlierLead.outlier_ratio.desc(), OutlierLead.views_per_day.desc(), OutlierLead.id.desc())
    elif sort_by == "views":
        query = query.order_by(OutlierLead.views.desc(), OutlierLead.id.desc())
    elif sort_by == "newest":
        query = query.order_by(OutlierLead.upload_date.desc(), OutlierLead.discovered_at.desc(), OutlierLead.id.desc())
    else:
        query = query.order_by(OutlierLead.views_per_day.desc(), OutlierLead.outlier_ratio.desc(), OutlierLead.id.desc())

    return db.scalars(query.limit(limit)).all()


@router.post("/scans", response_model=ScanJobOut, status_code=status.HTTP_202_ACCEPTED)
async def start_scan_job(payload: ScanRequest):
    """Start a non-blocking 2-stage background Shorts scan (0 YouTube API quota units)."""
    _ensure_channel_exists(payload.channel_id)
    try:
        validate_scan_request(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return scan_registry.start(payload)


@router.get("/scans/{scan_id}", response_model=ScanJobOut)
async def get_scan_job(scan_id: str):
    """Poll live progress of a background scan without touching SQLite."""
    job = scan_registry.get(scan_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Scan job not found or expired.")
    return job


@router.post("/scan", response_model=ActionOut)
async def run_scan(payload: ScanRequest):
    """Run a non-blocking 2-stage Shorts discovery scan off the event loop (0 API units)."""
    _ensure_channel_exists(payload.channel_id)
    try:
        validate_scan_request(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing_ids = await asyncio.to_thread(load_existing_video_ids, payload.channel_id)
    try:
        label, found, rejected, checked = await asyncio.to_thread(
            run_discovery_pipeline,
            payload,
            existing_video_ids=existing_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Outlier scan failed: {exc}") from exc

    created, skipped = await asyncio.to_thread(
        persist_scan_results,
        payload.channel_id,
        found,
        update_existing=(payload.source_mode == "url"),
    )
    rej_summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in rejected.items())
    msg = f"Scan complete for {label}: {created} new leads ({checked} checked, {skipped} duplicates"
    if rej_summary:
        msg += f"; filtered: {rej_summary}"
    msg += ")."
    return ActionOut(ok=True, message=msg, count=created, rejected=rejected)


@router.post("/inspect", response_model=LeadOut)
async def inspect_url(payload: InspectRequest):
    """Inspect a single validated YouTube URL off the event loop and save it as a lead."""
    _ensure_channel_exists(payload.channel_id)
    try:
        validated_url = validate_youtube_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        data = await asyncio.to_thread(inspect_single_youtube_url, validated_url, fetch_subtitles=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    def _save_single() -> LeadOut:
        db = SessionLocal()
        try:
            lead, _is_new = upsert_lead_record(
                db, payload.channel_id, data, update_existing=True
            )
            if lead is None:
                raise HTTPException(
                    status_code=422, detail="Extracted URL had no usable video page URL."
                )
            db.commit()
            db.refresh(lead)
            return LeadOut.model_validate(lead)
        finally:
            db.close()

    return await asyncio.to_thread(_save_single)


@router.post("/leads/bulk-dismiss", response_model=ActionOut)
def bulk_dismiss_leads(payload: BulkDismissRequest, db: Session = Depends(get_db)):
    """Dismiss matching junk, stale, non-Short, or visible leads in one click."""
    query = select(OutlierLead)
    if payload.lead_ids:
        query = query.where(OutlierLead.id.in_(payload.lead_ids))
    else:
        if payload.channel_id is not None:
            query = query.where(OutlierLead.channel_id == payload.channel_id)
        if payload.status:
            query = query.where(OutlierLead.status == payload.status)
        else:
            # Never auto-dismiss promoted leads unless explicitly selected by ID.
            query = query.where(OutlierLead.status.in_(("new", "saved")))

        if payload.non_shorts_only and payload.older_than_days is not None:
            cutoff = (datetime.now(UTC) - timedelta(days=payload.older_than_days)).strftime("%Y-%m-%d")
            query = query.where(
                OutlierLead.is_short.is_(False)
                | (OutlierLead.upload_date == "")
                | (OutlierLead.upload_date < cutoff)
            )
        elif payload.non_shorts_only:
            query = query.where(OutlierLead.is_short.is_(False))
        elif payload.older_than_days is not None:
            cutoff = (datetime.now(UTC) - timedelta(days=payload.older_than_days)).strftime("%Y-%m-%d")
            query = query.where(
                (OutlierLead.upload_date == "") | (OutlierLead.upload_date < cutoff)
            )

        if payload.max_views is not None:
            query = query.where(OutlierLead.views < payload.max_views)

    leads = db.scalars(query).all()
    count = 0
    for lead in leads:
        if lead.status != "dismissed":
            lead.status = "dismissed"
            count += 1
    db.commit()
    return ActionOut(ok=True, message=f"Dismissed {count} lead(s).", count=count)


@router.delete("/leads/dismissed", response_model=ActionOut)
def purge_dismissed_leads(channel_id: int | None = None, db: Session = Depends(get_db)):
    """Permanently remove unlinked dismissed leads to keep SQLite clean."""
    linked_ids = set(
        db.scalars(select(ClipQueue.lead_id).where(ClipQueue.lead_id.is_not(None))).all()
    )
    stmt = delete(OutlierLead).where(OutlierLead.status == "dismissed")
    if channel_id is not None:
        stmt = stmt.where(OutlierLead.channel_id == channel_id)
    if linked_ids:
        stmt = stmt.where(OutlierLead.id.not_in(linked_ids))
    result = db.execute(stmt)
    db.commit()
    removed = int(result.rowcount or 0)
    return ActionOut(ok=True, message=f"Removed {removed} dismissed lead(s).", count=removed)


@router.patch("/leads/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db)):
    lead = _get_lead(db, lead_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(lead, key, value)
    db.commit()
    db.refresh(lead)
    return lead


@router.delete("/leads/{lead_id}", response_model=ActionOut)
def delete_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = _get_lead(db, lead_id)
    db.delete(lead)
    db.commit()
    return ActionOut(message="Lead removed.")


@router.post("/leads/{lead_id}/promote", response_model=ActionOut)
def promote_lead(lead_id: int, db: Session = Depends(get_db)):
    """Turn a validated outlier into a draft queue item."""
    lead = _get_lead(db, lead_id)
    existing = db.scalar(select(ClipQueue).where(ClipQueue.lead_id == lead.id))
    if existing is not None:
        return ActionOut(message="Lead is already in the queue.", id=existing.id)

    clip = ClipQueue(
        channel_id=lead.channel_id,
        lead_id=lead.id,
        title=lead.source_title[:100] or "Untitled concept",
        description=f"Concept reference: {lead.source_url}\n\n#Shorts",
        tags_json="[]",
        hook_shape=(lead.hook_breakdown.splitlines()[0].strip()[:160] if lead.hook_breakdown else ""),
        clip_duration_sec=float(lead.duration_sec or 0.0),
        status="draft",
    )
    lead.status = "promoted"
    db.add(clip)
    db.flush()

    try:
        channel = db.get(Channel, lead.channel_id)
        capture_lead_promotion_memory(db, lead, clip, channel)
    except Exception:
        # Sparse metadata must never fail lead promotion.
        pass

    db.commit()
    db.refresh(clip)
    return ActionOut(message="Lead promoted to the edit queue.", id=clip.id)


@router.get("/raw-assets")
def list_raw_assets():
    """Files pulled down during manual URL inspection."""
    folder: Path = settings.STORAGE_RAW_DIR
    files = [
        {"name": p.name, "size_bytes": p.stat().st_size}
        for p in sorted(folder.iterdir())
        if p.is_file() and not p.name.startswith(".")
    ]
    return {"files": files}
