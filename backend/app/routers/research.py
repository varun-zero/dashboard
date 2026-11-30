from __future__ import annotations

from pathlib import Path

import yt_dlp
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Channel, ClipQueue, OutlierLead
from app.schemas import ActionOut, InspectRequest, LeadOut, LeadUpdate, ScanRequest
from app.services.outlier_scanner import scan_youtube_shorts_outliers

router = APIRouter(prefix="/api/research", tags=["research"])


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _get_lead(db: Session, lead_id: int) -> OutlierLead:
    lead = db.get(OutlierLead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Outlier lead not found")
    return lead


def _normalize_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/")


def _maybe_save_subtitles(url: str, video_id: str) -> str:
    """Best-effort reference subtitle pull into storage/raw_leads. Zero API quota."""
    try:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "ignoreerrors": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["en", "en-US", "en-orig"],
            "subtitlesformat": "vtt",
            "paths": {"home": str(settings.STORAGE_RAW_DIR)},
            "outtmpl": {"subtitle": f"{video_id}.%(ext)s"},
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        candidates = sorted(settings.STORAGE_RAW_DIR.glob(f"{video_id}*.vtt"))
        if candidates:
            text = candidates[0].read_text(encoding="utf-8", errors="ignore")[:5000]
            return f"[auto subtitle: {candidates[0].name}]\n{text}"
    except Exception:
        pass
    return ""


def _extract_single(url: str) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": False,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not inspect URL: {exc}") from exc

    if info and info.get("entries"):
        info = next((e for e in info["entries"] if e), None)
    if not info:
        raise HTTPException(status_code=422, detail="No video metadata found at that URL.")

    duration = int(info.get("duration") or 0)
    views = int(info.get("view_count") or 0)
    subs = int(info.get("channel_follower_count") or 0)
    video_id = str(info.get("id") or "")
    return {
        "source_url": _normalize_url(info.get("webpage_url") or url),
        "source_title": str(info.get("title") or "")[:300],
        "creator_name": str(info.get("uploader") or info.get("channel") or "")[:120],
        "creator_subscribers": subs,
        "views": views,
        "outlier_ratio": round(views / max(subs, 100), 2),
        "duration_sec": duration,
        "platform": "youtube_shorts" if "youtube" in str(info.get("extractor") or "youtube") else "other",
        "video_id": video_id,
        "description": str(info.get("description") or "")[:2000],
    }


def _upsert_lead(db: Session, channel_id: int, data: dict) -> tuple[OutlierLead | None, bool]:
    url = _normalize_url(data.get("source_url"))
    if not url or len(url) > 500:
        return None, False
    existing = db.scalar(select(OutlierLead).where(OutlierLead.source_url == url))
    if existing is not None:
        return existing, False
    lead = OutlierLead(
        channel_id=channel_id,
        platform=data.get("platform", "youtube_shorts")[:32],
        source_url=url,
        source_title=str(data.get("source_title") or "Untitled")[:300],
        creator_name=str(data.get("creator_name") or "")[:120],
        creator_subscribers=int(data.get("creator_subscribers") or 0),
        views=int(data.get("views") or 0),
        outlier_ratio=float(data.get("outlier_ratio") or 0.0),
        duration_sec=int(data.get("duration_sec") or 0),
        transcript_or_notes=str(data.get("transcript_or_notes") or ""),
    )
    db.add(lead)
    return lead, True


@router.get("/leads", response_model=list[LeadOut])
def list_leads(
    channel_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    query = select(OutlierLead)
    if channel_id is not None:
        query = query.where(OutlierLead.channel_id == channel_id)
    if status:
        query = query.where(OutlierLead.status == status)
    return db.scalars(query.order_by(OutlierLead.outlier_ratio.desc(), OutlierLead.id.desc())).all()


@router.post("/scan", response_model=ActionOut)
def run_scan(payload: ScanRequest, db: Session = Depends(get_db)):
    """yt-dlp search scan — 0 YouTube Data API units consumed."""
    channel = _get_channel(db, payload.channel_id)
    query = (payload.query or channel.niche_category or channel.name).strip()
    try:
        found = scan_youtube_shorts_outliers(query, payload.max_results, payload.min_ratio)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Outlier scan failed: {exc}") from exc

    created = 0
    skipped = 0
    for item in found:
        lead, is_new = _upsert_lead(db, channel.id, item)
        if lead is not None and is_new:
            created += 1
        else:
            skipped += 1
    db.commit()
    return ActionOut(
        ok=True,
        message=f"Scan complete for '{query}'. {created} new leads, {skipped} duplicates/invalid.",
        count=created,
    )


@router.post("/inspect", response_model=LeadOut)
def inspect_url(payload: InspectRequest, db: Session = Depends(get_db)):
    """Inspect a single reference URL and save it as an outlier lead."""
    channel = _get_channel(db, payload.channel_id)
    data = _extract_single(payload.url)
    subtitle_text = _maybe_save_subtitles(payload.url, data.get("video_id", ""))
    data["transcript_or_notes"] = data["description"] + ("\n\n" + subtitle_text if subtitle_text else "")

    lead, is_new = _upsert_lead(db, channel.id, data)
    if lead is None:
        raise HTTPException(status_code=422, detail="Extracted URL had no usable video page URL.")
    if not is_new:
        return lead
    db.commit()
    db.refresh(lead)
    return lead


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
        status="draft",
    )
    lead.status = "promoted"
    db.add(clip)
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
