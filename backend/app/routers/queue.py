from __future__ import annotations

import json
import re
import shutil
import uuid
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db, get_quota_row, record_quota_usage
from app.models import Channel, ClipQueue, OutlierLead
from app.schemas import (
    ActionOut,
    AttachRequest,
    ClipOut,
    ClipUpdate,
    GeminiPacketOut,
    GeminiVerdictIn,
    LocalFileOut,
    MediaProbeOut,
    UploadOut,
)
from app.services import youtube_uploader
from app.services.media_processor import inspect_media

router = APIRouter(prefix="/api/queue", tags=["queue"])

UTC = timezone.utc

# -------------------------------------------------------- Gemini Web Bridge --
# Verbatim foundation for the 1-click copy / paste workflow.

def build_gemini_check_packet(channel_name: str, rulebook: str, lead_notes: str, clip_meta: dict) -> str:
    return f"""CHANNEL: {channel_name}
--- CHANNEL RULEBOOK ---
{rulebook or 'Keep hooks under 2 seconds, vertical 9:16, original transformed edit, zero watermarks, global Tier-1 English framing.'}

--- SOURCE OUTLIER / CONCEPT NOTES ---
{lead_notes or 'Original niche upload'}

--- EDITED CLIP METADATA ---
Duration: {clip_meta.get('duration_sec', 'N/A')}s | Resolution: {clip_meta.get('width', '?')}x{clip_meta.get('height', '?')}
Working Title: {clip_meta.get('title', 'Untitled')}

--- VISUAL QC (attached contact sheet) ---
{VISUAL_QC_INSTRUCTION}

Review this concept/edit against my channel rulebook and reply ONLY in this exact format:
SCORE: <1-10>
ORIGINALITY: <PASS or FAIL>
VERDICT: <APPROVED or REVISE>
TITLE: <optimized Shorts title under 75 chars>
TAGS: <comma, separated, tags>
NOTES: <2 concise sentences on hook strength and any required fix>
VISUAL_QC: <PASS or FAIL - if FAIL, state the framing/safe-zone/caption/watermark problem>
"""

# The visual check is performed against the attached <basename>_contact_sheet.jpg.
VISUAL_QC_INSTRUCTION = (
    "Check the attached contact sheet: verify 9:16 framing, that all text stays inside "
    "the amber safe-zone box, caption legibility, and zero watermarks."
)

def parse_gemini_verdict(raw_text: str) -> dict:
    def grab(label: str, default: str = "") -> str:
        m = re.search(rf"^{label}:\s*(.+)$", raw_text, flags=re.IGNORECASE | re.MULTILINE)
        return m.group(1).strip() if m else default

    score_match = re.search(r"(\d+)", grab("SCORE", "0"))
    score = int(score_match.group(1)) if score_match else None
    verdict_raw = grab("VERDICT", "revise").lower()
    verdict = "approved" if "approve" in verdict_raw else "revise"
    tags = [t.strip() for t in grab("TAGS", "").split(",") if t.strip()]

    visual_raw = grab("VISUAL_QC", "pass").strip()
    visual_ok = "fail" not in visual_raw.lower()
    notes = grab("NOTES", raw_text[:500])
    if not visual_ok:
        verdict = "revise"
        notes = f"[VISUAL_QC FAIL: {visual_raw}] {notes}".strip()

    return {
        "gemini_score": score,
        "gemini_verdict": verdict,
        "title": grab("TITLE", ""),
        "tags": tags,
        "gemini_notes": notes,
        "visual_qc_pass": visual_ok,
    }


# ------------------------------------------------------------ slot calculator --

def _parse_hhmm(value: str | None) -> time:
    try:
        return datetime.strptime(value or "09:00", "%H:%M").time()
    except (ValueError, TypeError):
        return time(hour=9)


def _parse_rfc3339(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _to_rfc3339(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def compute_next_publish_at(
    channel: Channel,
    db: Session,
    exclude_clip_id: int | None = None,
    now: datetime | None = None,
) -> str:
    """Next open RFC3339 UTC slot.

    2/day channels are spaced 8-12h apart; 1/day channels use slot 1 only.
    Existing scheduled clips are respected and the daily target is a hard cap.
    """
    try:
        tz = ZoneInfo(channel.timezone or "UTC")
    except Exception:
        tz = UTC

    now_utc = (now or datetime.now(UTC)).astimezone(UTC)
    now_local = now_utc.astimezone(tz)

    slot_values = {_parse_hhmm(channel.slot_1_time)}
    if channel.target_daily_uploads >= 2:
        slot_values.add(_parse_hhmm(channel.slot_2_time))
    slots = sorted(slot_values)

    query = select(ClipQueue).where(
        ClipQueue.channel_id == channel.id,
        ClipQueue.scheduled_publish_at.is_not(None),
    )
    if exclude_clip_id is not None:
        query = query.where(ClipQueue.id != exclude_clip_id)
    existing: list[datetime] = []
    for row in db.scalars(query).all():
        parsed = _parse_rfc3339(row.scheduled_publish_at)
        if parsed:
            existing.append(parsed)

    min_gap = timedelta(hours=8) if channel.target_daily_uploads >= 2 else timedelta(hours=1)
    max_gap = timedelta(hours=12) if channel.target_daily_uploads >= 2 else None

    candidates: list[tuple[int, int, datetime]] = []
    for offset in range(8):
        day = now_local.date() + timedelta(days=offset)
        day_busy = sum(1 for dt in existing if dt.astimezone(tz).date() == day)
        if day_busy >= channel.target_daily_uploads:
            continue
        for slot in slots:
            local_candidate = datetime.combine(day, slot, tzinfo=tz)
            if local_candidate <= now_utc + timedelta(minutes=2):
                continue
            candidate = local_candidate.astimezone(UTC)
            if any(abs(candidate - other) < min_gap for other in existing):
                continue
            paired = True
            if max_gap is not None and existing:
                paired = any(min_gap <= abs(candidate - other) <= max_gap for other in existing)
            candidates.append((day_busy, 0 if paired else 1, candidate))

    if candidates:
        # Pairing inside the 8-12h window takes priority over a quieter day;
        # otherwise we would silently drift a 2/day channel to a 24h gap.
        candidates.sort(key=lambda item: (item[1], item[0], item[2]))
        return _to_rfc3339(candidates[0][2])

    # Defensive fallback (e.g. every timezone slot in the next 8 days is past).
    return _to_rfc3339(now_utc + timedelta(hours=12))


# ------------------------------------------------------------------- helpers --

def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _get_clip(db: Session, clip_id: int) -> ClipQueue:
    clip = db.get(ClipQueue, clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="Queue item not found")
    return clip


def _ready_dir() -> Path:
    folder = Path(settings.STORAGE_READY_DIR).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _safe_path_in_ready(file_name: str) -> Path:
    candidate = (_ready_dir() / Path(file_name).name).resolve()
    if candidate.parent != _ready_dir():
        raise HTTPException(status_code=400, detail="Invalid file name.")
    if candidate.suffix.lower() != ".mp4":
        raise HTTPException(status_code=400, detail="Only .mp4 edits can be attached.")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {candidate.name}")
    return candidate


def _create_clip_from_path(db: Session, channel_id: int, file_path: Path, lead_id: int | None = None) -> ClipQueue:
    _get_channel(db, channel_id)
    if lead_id is not None and db.get(OutlierLead, lead_id) is None:
        raise HTTPException(status_code=404, detail="Linked lead not found")
    title = re.sub(r"[_-]+", " ", file_path.stem).strip()[:100] or "Untitled Short"
    clip = ClipQueue(
        channel_id=channel_id,
        lead_id=lead_id,
        local_file_path=str(file_path),
        title=title,
        description="#Shorts",
        tags_json="[]",
        status="draft",
    )
    db.add(clip)
    db.commit()
    db.refresh(clip)
    return clip


def _clip_metadata(db: Session, clip: ClipQueue) -> dict:
    meta: dict = {"title": clip.title}
    if clip.local_file_path and Path(clip.local_file_path).is_file():
        try:
            meta.update(inspect_media(clip.local_file_path))
        except Exception:
            pass
    return meta


def _lead_notes(db: Session, clip: ClipQueue) -> str:
    if clip.lead_id is None:
        return ""
    lead = db.get(OutlierLead, clip.lead_id)
    if lead is None:
        return ""
    return "\n".join(part for part in (lead.transcript_or_notes, lead.hook_breakdown) if part)


# -------------------------------------------------------------- upload core --

def _perform_upload(clip: ClipQueue, db: Session) -> dict:
    channel = _get_channel(db, clip.channel_id)
    token_path = settings.CREDENTIALS_DIR / f"token_{channel.slug}.json"
    if not channel.is_authenticated or not token_path.exists():
        raise RuntimeError("Connect this channel's YouTube account before uploading.")
    if not clip.local_file_path or not Path(clip.local_file_path).is_file():
        raise RuntimeError("No local edited MP4 is attached to this queue item.")

    quota = get_quota_row(db)
    if quota.uploads_used >= settings.DAILY_UPLOAD_QUOTA:
        raise RuntimeError("Daily local upload cap reached (uploads X/100).")

    clip.status = "uploading"
    db.commit()

    tags: list[str] = []
    try:
        loaded = json.loads(clip.tags_json or "[]")
        if isinstance(loaded, list):
            tags = [str(tag) for tag in loaded]
    except (ValueError, TypeError):
        tags = []

    thumbnail = clip.thumbnail_path if clip.thumbnail_path and Path(clip.thumbnail_path).is_file() else None
    result = youtube_uploader.upload_short(
        slug=channel.slug,
        file_path=clip.local_file_path,
        title=clip.title or "Untitled Short",
        description=clip.description or "#Shorts",
        tags=tags,
        category_id=clip.category_id or "22",
        privacy_status=clip.privacy_status or "public",
        publish_at_iso=clip.scheduled_publish_at,
        thumbnail_path=thumbnail,
    )

    record_quota_usage(db, uploads=1, general=1)  # videos.insert
    if result.get("thumbnail_applied"):
        record_quota_usage(db, general=50)  # thumbnails.set

    clip.youtube_video_id = result["youtube_video_id"]
    clip.status = "published"
    clip.published_at = datetime.now(UTC)
    clip.error_log = None

    # Move finished edits out of the ready folder into the archive.
    source = Path(clip.local_file_path)
    try:
        destination = settings.STORAGE_ARCHIVE_DIR / source.name
        if destination.exists():
            destination = settings.STORAGE_ARCHIVE_DIR / f"{uuid.uuid4().hex[:6]}_{source.name}"
        shutil.move(str(source), str(destination))
        clip.local_file_path = str(destination)
    except Exception:
        pass

    db.commit()
    return result


def publish_due_scheduled_clips() -> dict:
    """APScheduler hook. Opt in with AUTO_PUBLISH_ENABLED=true."""
    if not settings.AUTO_PUBLISH_ENABLED:
        return {"enabled": False, "published": 0, "errors": []}

    db = SessionLocal()
    published = 0
    errors: list[str] = []
    try:
        now = datetime.now(UTC)
        clips = db.scalars(
            select(ClipQueue).where(
                ClipQueue.status == "approved",
                ClipQueue.scheduled_publish_at.is_not(None),
            )
        ).all()
        for clip in clips:
            due = _parse_rfc3339(clip.scheduled_publish_at)
            if due is not None and due <= now:
                try:
                    _perform_upload(clip, db)
                    published += 1
                except Exception as exc:
                    errors.append(f"clip {clip.id}: {exc}")
    finally:
        db.close()
    return {"enabled": True, "published": published, "errors": errors}


# ------------------------------------------------------------------ endpoints --

@router.get("/clips", response_model=list[ClipOut])
def list_clips(channel_id: int | None = None, db: Session = Depends(get_db)):
    query = select(ClipQueue)
    if channel_id is not None:
        query = query.where(ClipQueue.channel_id == channel_id)
    return db.scalars(query.order_by(ClipQueue.id.desc())).all()


@router.get("/local-files", response_model=list[LocalFileOut])
def list_local_files(db: Session = Depends(get_db)):
    """Unattached .mp4 files sitting in storage/ready_edits."""
    attached = {
        str(Path(path).resolve()).casefold()
        for path in db.scalars(
            select(ClipQueue.local_file_path).where(ClipQueue.local_file_path.is_not(None))
        ).all()
    }
    results: list[LocalFileOut] = []
    for path in sorted(_ready_dir().glob("*.mp4")):
        if str(path.resolve()).casefold() in attached:
            continue
        stat = path.stat()
        sheet = _ready_dir() / f"{path.stem}_contact_sheet.jpg"
        results.append(
            LocalFileOut(
                file_name=path.name,
                size_bytes=stat.st_size,
                modified_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                media_url=f"/media/{quote(path.name)}",
                contact_sheet_url=(
                    f"/media/{quote(sheet.name)}" if sheet.is_file() else None
                ),
            )
        )
    return results


@router.post("/attach", response_model=ClipOut, status_code=201)
def attach_local_file(payload: AttachRequest, db: Session = Depends(get_db)):
    path = _safe_path_in_ready(payload.file_name)
    return _create_clip_from_path(db, payload.channel_id, path, payload.lead_id)


@router.post("/upload-file", response_model=ClipOut, status_code=201)
async def upload_local_file(
    channel_id: int = Form(...),
    lead_id: int | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    name = Path(file.filename or "edit.mp4").name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not safe_name.lower().endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Only .mp4 edits can be attached.")
    destination = _ready_dir() / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    with destination.open("wb") as handle:
        while chunk := await file.read(1024 * 1024):
            handle.write(chunk)
    await file.close()
    return _create_clip_from_path(db, channel_id, destination, lead_id)


@router.patch("/clips/{clip_id}", response_model=ClipOut)
def update_clip(clip_id: int, payload: ClipUpdate, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    data = payload.model_dump(exclude_unset=True)
    if "tags" in data:
        clip.tags_json = json.dumps(data.pop("tags") or [], ensure_ascii=False)
    for key, value in data.items():
        setattr(clip, key, value)
    db.commit()
    db.refresh(clip)
    return clip


@router.delete("/clips/{clip_id}", response_model=ActionOut)
def delete_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    db.delete(clip)
    db.commit()
    return ActionOut(message="Queue item deleted.")


@router.post("/clips/{clip_id}/probe", response_model=MediaProbeOut)
def probe_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    if not clip.local_file_path:
        raise HTTPException(status_code=400, detail="No local file attached to probe.")
    try:
        meta = inspect_media(clip.local_file_path)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return MediaProbeOut(
        width=meta["width"],
        height=meta["height"],
        duration_sec=meta["duration_sec"],
        fps=meta.get("fps"),
        is_short_eligible=meta["is_short_eligible"],
    )


@router.get("/clips/{clip_id}/gemini-packet", response_model=GeminiPacketOut)
def gemini_packet(clip_id: int, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    channel = _get_channel(db, clip.channel_id)
    packet = build_gemini_check_packet(
        channel_name=channel.name,
        rulebook=channel.gemini_rulebook,
        lead_notes=_lead_notes(db, clip),
        clip_meta=_clip_metadata(db, clip),
    )
    return GeminiPacketOut(packet=packet)


@router.post("/clips/{clip_id}/gemini-verdict", response_model=ClipOut)
def apply_gemini_verdict(clip_id: int, payload: GeminiVerdictIn, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    parsed = parse_gemini_verdict(payload.raw_text)
    if parsed["gemini_score"] is not None:
        clip.gemini_score = max(1, min(10, parsed["gemini_score"]))
    clip.gemini_verdict = parsed["gemini_verdict"]
    clip.gemini_notes = parsed["gemini_notes"]
    if parsed["title"]:
        clip.title = parsed["title"][:100]
    if parsed["tags"]:
        clip.tags_json = json.dumps(parsed["tags"], ensure_ascii=False)
    clip.status = "approved" if parsed["gemini_verdict"] == "approved" else "draft"
    db.commit()
    db.refresh(clip)
    return clip


@router.post("/clips/{clip_id}/schedule", response_model=ClipOut)
def schedule_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    channel = _get_channel(db, clip.channel_id)
    clip.scheduled_publish_at = compute_next_publish_at(channel, db, exclude_clip_id=clip.id)
    if clip.status in {"draft", "ready_for_gemini"}:
        clip.status = "approved"
    db.commit()
    db.refresh(clip)
    return clip


@router.post("/clips/{clip_id}/upload", response_model=UploadOut)
def upload_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    try:
        result = _perform_upload(clip, db)
    except Exception as exc:
        clip.status = "failed"
        clip.error_log = str(exc)
        db.commit()
        lowered = str(exc).lower()
        code = 429 if "cap" in lowered or "quota" in lowered else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    db.refresh(clip)
    return UploadOut(
        youtube_video_id=result["youtube_video_id"],
        thumbnail_applied=bool(result.get("thumbnail_applied")),
        probe=result.get("probe", {}),
        clip=clip,
    )
