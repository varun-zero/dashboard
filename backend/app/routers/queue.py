from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from editor.pipeline.spec_linter import lint_spec  # noqa: E402
from editor.pipeline.spec_schema import EditSpec  # noqa: E402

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
from app.services.memory import detect_unbacked_claim_warnings, get_active_memory_for_gemini
from app.services.youtube_auth import TokenExpiredError, get_token_path

router = APIRouter(prefix="/api/queue", tags=["queue"])

UTC = timezone.utc

# -------------------------------------------------------- Gemini Web Bridge --
# Verbatim foundation for the 1-click copy / paste workflow.

SPECS_DIR = ROOT_DIR / "editor" / "specs"

VISUAL_QC_INSTRUCTION = (
    "Inspect BOTH attached files. (1) The .mp4 video: judge pacing, dead air, caption "
    "spacing and audio-to-caption sync, audio mix under speech, and spoken accuracy "
    "against the transcript below. (2) The 2x3 _contact_sheet.jpg: verify every text "
    "element clears the amber safe-zone box exactly (top 288px, bottom 672px, left "
    "48px, right 192px in 1080x1920), caption legibility, face centering clear of the "
    "right 192px icon rail, and zero third-party watermarks."
)


def _resolve_edit_spec(local_path: str | None, channel_slug: str = "") -> dict | None:
    """Load the EditSpec for a ready_edits MP4, strictly confined to editor/specs/."""
    if not local_path:
        return None
    stem = Path(local_path).stem
    if not stem:
        return None
    specs_root = SPECS_DIR.resolve()
    candidate = (specs_root / f"{stem}.json").resolve()
    if candidate.parent != specs_root or not candidate.is_file():
        return None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def format_lead_packet_notes(lead: OutlierLead | None) -> str:
    """Real lead context for SOURCE OUTLIER / CONCEPT NOTES (never fabricated)."""
    if lead is None:
        return ""
    lines = [
        f"Lead #{lead.id} | {lead.source_title or 'Untitled'}",
        f"Creator: {lead.creator_name or 'unknown'} | Subscribers: {lead.creator_subscribers or 0:,} | "
        f"Views: {lead.views or 0:,} | Outlier ratio: {lead.outlier_ratio or 0.0:.2f}x",
        f"Source: {lead.source_url}",
    ]
    for label, value in (
        ("Notes", lead.transcript_or_notes),
        ("Hook breakdown", lead.hook_breakdown),
    ):
        if value:
            lines.append(f"{label}: {value}")
    return "\n".join(lines)


def _infer_lead_id_from_stem(stem: str, channel_slug: str) -> tuple[int | None, bool]:
    """Parse <channel_slug>_<lead_id>[_vX] stems into (lead_id, is_variant)."""
    if not stem or not channel_slug:
        return None, False
    match = re.match(
        rf"^{re.escape(channel_slug)}_(\d+)(?:_(v[A-Za-z0-9]+))?$",
        stem,
        flags=re.IGNORECASE,
    )
    if not match:
        return None, False
    return int(match.group(1)), bool(match.group(2))


def resolve_packet_lead(db: Session, clip: ClipQueue, channel_slug: str) -> OutlierLead | None:
    """Resolve the real lead for a locally attached <slug>_<lead_id>[_vX].mp4."""
    if clip.lead_id is not None:
        return db.get(OutlierLead, clip.lead_id)
    if not clip.local_file_path:
        return None
    lead_id, _is_variant = _infer_lead_id_from_stem(Path(clip.local_file_path).stem, channel_slug)
    if lead_id is None:
        return None
    return db.scalar(
        select(OutlierLead).where(
            OutlierLead.channel_id == clip.channel_id,
            OutlierLead.id == lead_id,
        )
    )


def build_spec_qc_block(spec: dict | None) -> str:
    """Read-only EditSpec + transcript + linter block for the Gemini packet."""
    if not spec:
        return "No matching EditSpec found in editor/specs/; transcript unavailable."

    hook = spec.get("hook") or {}
    captions = spec.get("captions") or []
    words = [str(item.get("word", "")).strip() for item in captions if isinstance(item, dict)]
    words = [word for word in words if word]
    transcript = " ".join(words)
    starts = [float(item.get("start", 0.0)) for item in captions if isinstance(item, dict)]
    ends = [float(item.get("end", 0.0)) for item in captions if isinstance(item, dict)]
    span = max(ends) - min(starts) if starts and ends else float(spec.get("duration_sec") or 0.0)
    wps = round(len(words) / span, 2) if span > 0 else 0.0

    lines = [
        f"Engine / Layout / Theme: {spec.get('engine', '?')} | "
        f"{spec.get('layout_mode', '?')} | {spec.get('theme', '?')}",
    ]
    if spec.get("template"):
        lines.append(f"Template: {spec.get('template')}")
    lines.extend([
        f'Hook Card: "{hook.get("headline", "")}" ({float(hook.get("duration_sec", 0.0)):.1f}s)',
        f"Full Caption Transcript ({len(words)} words, {wps} words/sec): {transcript or '(none)'}",
    ])

    sources = spec.get("fact_sources") or []
    if sources:
        for item in sources:
            if isinstance(item, dict):
                lines.append(f'Fact Source: {item.get("claim", "")} -> {item.get("source_url", "")}')
    else:
        lines.append("Fact Sources: None listed")

    try:
        parsed = EditSpec.model_validate(spec)
        report = lint_spec(parsed, strict=True)
        if report.errors or report.warnings:
            lines.append("Linter Status: ISSUES")
            for issue in list(report.errors) + list(report.warnings):
                lines.append(f"- [{issue.severity.upper()}:{issue.code}] {issue.message}")
        else:
            lines.append("Linter Status: PASS")
    except Exception as exc:  # invalid / partial spec must never break the packet
        lines.append(f"Linter Status: INVALID SPEC ({exc})")

    return "\n".join(lines)


def build_gemini_check_packet(
    channel_name: str,
    rulebook: str,
    lead_notes: str,
    clip_meta: dict,
    *,
    skill_slug: str = "castcutsfm",
    spec_qc_block: str = "",
    approved_lessons: list[dict] | None = None,
    top_hook_shapes: list[dict] | None = None,
    unbacked_claim_warnings: list[str] | None = None,
) -> str:
    memory_sections: list[str] = []

    if approved_lessons:
        lines = [
            f"- [{item.get('confidence', 'hunch')}, {item.get('evidence_count', 1)} clip(s)] {item.get('lesson_text', '')}"
            for item in approved_lessons[:5]
            if item.get("lesson_text")
        ]
        if lines:
            memory_sections.append(
                "CHANNEL APPROVED LESSONS (ACTIVE RULES):\n" + "\n".join(lines)
            )
    else:
        memory_sections.append(
            "CHANNEL APPROVED LESSONS (ACTIVE RULES):\n- None approved yet."
        )

    if top_hook_shapes:
        shape_lines = []
        for item in top_hook_shapes[:3]:
            shape = item.get("hook_shape", "")
            count = item.get("count", 0)
            example = item.get("example", "")
            if shape:
                suffix = f' — e.g. "{example}"' if example else ""
                shape_lines.append(f"- {shape} ({count}x){suffix}")
        if shape_lines:
            memory_sections.append(
                "PROVEN HOOK SHAPES (PATTERNS SO FAR):\n" + "\n".join(shape_lines)
            )

    if unbacked_claim_warnings:
        warn_lines = "\n".join(f"- {w}" for w in unbacked_claim_warnings)
        memory_sections.append(f"--- FACT-CHECK WARNINGS ---\n{warn_lines}")

    memory_block = "\n\n".join(memory_sections)

    return f"""@{skill_slug}-shorts-auditor-v2
CHANNEL: {channel_name}
--- CHANNEL RULEBOOK ---
{rulebook or 'Keep hooks under 2 seconds, vertical 9:16, original transformed edit, zero watermarks, global Tier-1 English framing.'}

{memory_block}

--- SOURCE OUTLIER / CONCEPT NOTES ---
{lead_notes or 'Original niche upload'}

--- EDITED CLIP METADATA ---
Duration: {clip_meta.get('duration_sec', 'N/A')}s | Resolution: {clip_meta.get('width', '?')}x{clip_meta.get('height', '?')}
Working Title: {clip_meta.get('title', 'Untitled')}

--- EDIT SPEC & TRANSCRIPT ---
{spec_qc_block or 'No matching EditSpec found in editor/specs/; transcript unavailable.'}

--- VISUAL & MULTIMODAL QC ---
{VISUAL_QC_INSTRUCTION}

Review this concept/edit against my channel rulebook and reply ONLY in this exact format:
SCORE: <1-10>
ORIGINALITY: <PASS or FAIL>
VISUAL_QC: <PASS or FAIL - if FAIL, state the framing/safe-zone/caption/watermark problem>
VERDICT: <APPROVED or REVISE>
TITLE: <optimized Shorts title under 65 chars>
TAGS: <comma, separated, tags>
NOTES: <concise pipe-delimited notes on hook strength and any required fix>
"""


def parse_gemini_verdict(raw_text: str) -> dict:
    """Parse strict 7-line Gemini verdict (tolerating optional markdown bullets/bolding and pipe-delimited NOTES)."""
    def grab(label: str, default: str = "") -> str:
        # Matches e.g. "VISUAL_QC: FAIL - caption clipped", "**SCORE:** 8/10", "- NOTES: hook | pacing"
        pattern = rf"^\s*(?:[-*•]\s*)?(?:\*\*)?{label}(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+?)\s*(?:\*\*)?$"
        m = re.search(pattern, raw_text, flags=re.IGNORECASE | re.MULTILINE)
        return m.group(1).strip() if m else default

    score_raw = grab("SCORE", "")
    score_match = re.search(r"(\d+)", score_raw)
    score = int(score_match.group(1)) if score_match else None

    originality_raw = grab("ORIGINALITY", "pass").strip()
    originality_ok = "fail" not in originality_raw.lower()

    visual_raw = grab("VISUAL_QC", "pass").strip()
    visual_ok = "fail" not in visual_raw.lower()

    verdict_raw = grab("VERDICT", "revise").lower()
    verdict = "approved" if "approve" in verdict_raw else "revise"

    tags = [t.strip() for t in grab("TAGS", "").split(",") if t.strip()]
    notes = grab("NOTES", raw_text.strip()[:500])

    prefixes: list[str] = []
    if not originality_ok:
        verdict = "revise"
        prefixes.append(f"[ORIGINALITY FAIL: {originality_raw}]")
    if not visual_ok:
        verdict = "revise"
        prefixes.append(f"[VISUAL_QC FAIL: {visual_raw}]")
    if prefixes:
        notes = f"{' '.join(prefixes)} {notes}".strip()

    return {
        "gemini_score": score,
        "gemini_verdict": verdict,
        "title": grab("TITLE", ""),
        "tags": tags,
        "gemini_notes": notes,
        "originality_pass": originality_ok,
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
        candidates.sort(key=lambda item: (item[1], item[0], item[2]))
        return _to_rfc3339(candidates[0][2])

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


def _archive_dir() -> Path:
    folder = Path(settings.STORAGE_ARCHIVE_DIR).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _assert_confined_media_path(raw_path: str, *, allowed_suffixes: set[str] | None = None) -> Path:
    """Verify a media or thumbnail path resolves strictly inside storage/ready_edits or storage/archive."""
    resolved = Path(raw_path).resolve()
    allowed_roots = (_ready_dir(), _archive_dir())
    if not any(resolved.is_relative_to(root) for root in allowed_roots):
        raise HTTPException(
            status_code=400,
            detail="File path must reside inside storage/ready_edits or storage/archive.",
        )
    if allowed_suffixes and resolved.suffix.lower() not in allowed_suffixes:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{resolved.suffix}'.",
        )
    return resolved


def _safe_path_in_ready(file_name: str) -> Path:
    if not file_name or "/" in file_name or "\\" in file_name or ".." in file_name:
        raise HTTPException(status_code=400, detail="Invalid file name.")
    ready = _ready_dir()
    candidate = (ready / file_name).resolve()
    if not candidate.is_relative_to(ready) or candidate.parent != ready:
        raise HTTPException(status_code=400, detail="Invalid file name.")
    if candidate.suffix.lower() != ".mp4":
        raise HTTPException(status_code=400, detail="Only .mp4 edits can be attached.")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {candidate.name}")
    return candidate


def _create_clip_from_path(db: Session, channel_id: int, file_path: Path, lead_id: int | None = None) -> ClipQueue:
    channel = _get_channel(db, channel_id)
    inferred_lead_id, is_variant = _infer_lead_id_from_stem(file_path.stem, channel.slug)

    resolved_lead_id = lead_id
    if resolved_lead_id is not None:
        if db.get(OutlierLead, resolved_lead_id) is None:
            raise HTTPException(status_code=404, detail="Linked lead not found")
    elif inferred_lead_id is not None:
        matched_lead = db.scalar(
            select(OutlierLead).where(
                OutlierLead.channel_id == channel_id,
                OutlierLead.id == inferred_lead_id,
            )
        )
        if matched_lead is not None:
            resolved_lead_id = matched_lead.id

    edit_spec = _resolve_edit_spec(str(file_path), channel.slug)
    spec_engine = str(edit_spec.get("engine") or "")[:24] if edit_spec else ""
    spec_hook_shape = str(edit_spec.get("hook_shape") or "")[:160] if edit_spec else ""

    parent_clip_id: int | None = None
    if resolved_lead_id is not None:
        existing_rows = db.scalars(
            select(ClipQueue)
            .where(
                ClipQueue.channel_id == channel_id,
                ClipQueue.lead_id == resolved_lead_id,
            )
            .order_by(ClipQueue.id.desc())
        ).all()

        # First priority: reuse any promoted row waiting for a local MP4 file (avoids Promote vs Attach duplicates).
        unattached = next(
            (row for row in existing_rows if not row.local_file_path and row.status != "published"),
            None,
        )
        # Second priority (non-variant re-attach): update an existing non-published row for the same lead/stem.
        same_lead_active = (
            next(
                (
                    row
                    for row in existing_rows
                    if row.status != "published"
                    and (
                        not row.local_file_path
                        or Path(row.local_file_path).stem.casefold() == file_path.stem.casefold()
                    )
                ),
                None,
            )
            if not is_variant
            else None
        )
        target = unattached if not is_variant else None
        if target is None:
            target = same_lead_active

        if target is not None:
            target.local_file_path = str(file_path)
            if spec_engine and not target.engine_used:
                target.engine_used = spec_engine
            if spec_hook_shape and not target.hook_shape:
                target.hook_shape = spec_hook_shape
            if target.status == "draft":
                target.status = "ready_for_gemini"
            db.commit()
            db.refresh(target)
            return target

        if is_variant and existing_rows:
            parent_clip_id = existing_rows[0].id

    title = re.sub(r"[_-]+", " ", file_path.stem).strip()[:100] or "Untitled Short"
    clip = ClipQueue(
        channel_id=channel_id,
        lead_id=resolved_lead_id,
        parent_clip_id=parent_clip_id,
        local_file_path=str(file_path),
        title=title,
        description="#Shorts",
        tags_json="[]",
        engine_used=spec_engine,
        hook_shape=spec_hook_shape,
        status="draft",
    )
    db.add(clip)
    db.commit()
    db.refresh(clip)
    return clip


def _lead_notes(db: Session, clip: ClipQueue) -> str:
    if clip.lead_id is None:
        return ""
    lead = db.get(OutlierLead, clip.lead_id)
    if lead is None:
        return ""
    return "\n".join(part for part in (lead.transcript_or_notes, lead.hook_breakdown) if part)


# -------------------------------------------------------------- upload core --

def _prepare_upload_payload(clip_id: int) -> dict:
    """Validate prerequisites and mark clip uploading in a short DB transaction (no network I/O)."""
    db = SessionLocal()
    try:
        clip = _get_clip(db, clip_id)
        channel = _get_channel(db, clip.channel_id)
        token_path = get_token_path(channel.slug)
        if not channel.is_authenticated or not token_path.exists():
            raise RuntimeError("Connect this channel's YouTube account before uploading.")
        if not clip.local_file_path:
            raise RuntimeError("No local edited MP4 is attached to this queue item.")
        confined_video = _assert_confined_media_path(
            clip.local_file_path, allowed_suffixes={".mp4"}
        )
        if not confined_video.is_file():
            raise RuntimeError("Attached MP4 file is missing on disk.")

        thumbnail: str | None = None
        if clip.thumbnail_path:
            confined_thumb = _assert_confined_media_path(
                clip.thumbnail_path, allowed_suffixes={".jpg", ".jpeg", ".png", ".webp"}
            )
            if confined_thumb.is_file():
                thumbnail = str(confined_thumb)

        quota = get_quota_row(db)
        if quota.uploads_used >= settings.DAILY_UPLOAD_QUOTA:
            raise RuntimeError("Daily local upload cap reached (uploads X/100).")

        tags: list[str] = []
        try:
            loaded = json.loads(clip.tags_json or "[]")
            if isinstance(loaded, list):
                tags = [str(tag) for tag in loaded]
        except (ValueError, TypeError):
            tags = []

        clip.status = "uploading"
        clip.error_log = None
        db.commit()

        return {
            "clip_id": clip.id,
            "slug": channel.slug,
            "file_path": str(confined_video),
            "title": clip.title or "Untitled Short",
            "description": clip.description or "#Shorts",
            "tags": tags,
            "category_id": clip.category_id or "22",
            "privacy_status": clip.privacy_status or "public",
            "publish_at_iso": clip.scheduled_publish_at,
            "thumbnail_path": thumbnail,
        }
    finally:
        db.close()


def _finalize_upload_success(clip_id: int, result: dict) -> ClipOut:
    """Commit upload result, quota usage, and archive move in a short DB transaction."""
    db = SessionLocal()
    try:
        clip = _get_clip(db, clip_id)
        record_quota_usage(db, uploads=1, general=1)  # videos.insert
        if result.get("thumbnail_applied"):
            record_quota_usage(db, general=50)  # thumbnails.set

        clip.youtube_video_id = result["youtube_video_id"]
        clip.status = "published"
        clip.published_at = datetime.now(UTC)
        clip.error_log = None

        if clip.local_file_path:
            source = Path(clip.local_file_path)
            try:
                destination = _archive_dir() / source.name
                if destination.exists():
                    destination = _archive_dir() / f"{uuid.uuid4().hex[:6]}_{source.name}"
                shutil.move(str(source), str(destination))
                clip.local_file_path = str(destination)
            except Exception:
                pass

        db.commit()
        db.refresh(clip)
        return ClipOut.model_validate(clip)
    finally:
        db.close()


def _finalize_upload_failure(clip_id: int, error_message: str) -> None:
    db = SessionLocal()
    try:
        clip = db.get(ClipQueue, clip_id)
        if clip is not None:
            clip.status = "failed"
            clip.error_log = error_message[:2000]
            db.commit()
    finally:
        db.close()


def _perform_upload_sync(clip_id: int) -> tuple[dict, ClipOut]:
    """Run full upload lifecycle without holding any DB session open during network transfer."""
    job = _prepare_upload_payload(clip_id)
    try:
        result = youtube_uploader.upload_short(
            slug=job["slug"],
            file_path=job["file_path"],
            title=job["title"],
            description=job["description"],
            tags=job["tags"],
            category_id=job["category_id"],
            privacy_status=job["privacy_status"],
            publish_at_iso=job["publish_at_iso"],
            thumbnail_path=job["thumbnail_path"],
        )
    except Exception as exc:
        _finalize_upload_failure(clip_id, str(exc))
        raise
    clip_out = _finalize_upload_success(clip_id, result)
    return result, clip_out


def publish_due_scheduled_clips() -> dict:
    """APScheduler hook. Opt in with AUTO_PUBLISH_ENABLED=true."""
    if not settings.AUTO_PUBLISH_ENABLED:
        return {"enabled": False, "published": 0, "errors": []}

    due_ids: list[int] = []
    db = SessionLocal()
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
                due_ids.append(clip.id)
    finally:
        db.close()

    published = 0
    errors: list[str] = []
    for cid in due_ids:
        try:
            _perform_upload_sync(cid)
            published += 1
        except Exception as exc:
            errors.append(f"clip {cid}: {exc}")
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
    ready = _ready_dir()
    for path in sorted(ready.glob("*.mp4")):
        if str(path.resolve()).casefold() in attached:
            continue
        stat = path.stat()
        sheet = ready / f"{path.stem}_contact_sheet.jpg"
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
):
    name = Path(file.filename or "edit.mp4").name
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not safe_name.lower().endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Only .mp4 edits can be attached.")

    destination = (_ready_dir() / f"{uuid.uuid4().hex[:8]}_{safe_name}").resolve()
    if not destination.is_relative_to(_ready_dir()):
        raise HTTPException(status_code=400, detail="Invalid upload destination.")

    total_written = 0
    try:
        with destination.open("wb") as handle:
            while chunk := await file.read(1024 * 1024):
                total_written += len(chunk)
                if total_written > settings.MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Upload exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
                    )
                await asyncio.to_thread(handle.write, chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    def _create_record() -> ClipOut:
        db = SessionLocal()
        try:
            clip = _create_clip_from_path(db, channel_id, destination, lead_id)
            return ClipOut.model_validate(clip)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            db.close()

    return await asyncio.to_thread(_create_record)


@router.patch("/clips/{clip_id}", response_model=ClipOut)
def update_clip(clip_id: int, payload: ClipUpdate, db: Session = Depends(get_db)):
    clip = _get_clip(db, clip_id)
    data = payload.model_dump(exclude_unset=True)
    if "tags" in data:
        clip.tags_json = json.dumps(data.pop("tags") or [], ensure_ascii=False)
    if "thumbnail_path" in data and data["thumbnail_path"]:
        confined = _assert_confined_media_path(
            data["thumbnail_path"], allowed_suffixes={".jpg", ".jpeg", ".png", ".webp"}
        )
        data["thumbnail_path"] = str(confined)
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
async def probe_clip(clip_id: int):
    db = SessionLocal()
    try:
        clip = _get_clip(db, clip_id)
        if not clip.local_file_path:
            raise HTTPException(status_code=400, detail="No local file attached to probe.")
        confined = _assert_confined_media_path(clip.local_file_path, allowed_suffixes={".mp4"})
    finally:
        db.close()

    try:
        meta = await asyncio.to_thread(inspect_media, str(confined))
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
async def gemini_packet(clip_id: int):
    db = SessionLocal()
    try:
        clip = _get_clip(db, clip_id)
        channel = _get_channel(db, clip.channel_id)
        channel_name = channel.name
        channel_slug = channel.slug
        rulebook = channel.gemini_rulebook
        packet_lead = resolve_packet_lead(db, clip, channel.slug)
        notes = format_lead_packet_notes(packet_lead) or _lead_notes(db, clip)
        clip_title = clip.title
        clip_description = clip.description or ""
        local_path = clip.local_file_path
        memory_ctx = get_active_memory_for_gemini(db, channel.id)
    finally:
        db.close()

    clip_meta: dict = {"title": clip_title}
    if local_path:
        try:
            confined = _assert_confined_media_path(local_path, allowed_suffixes={".mp4"})
            if confined.is_file():
                clip_meta.update(await asyncio.to_thread(inspect_media, str(confined)))
        except Exception:
            pass

    fact_warnings = detect_unbacked_claim_warnings(
        channel_slug,
        [clip_title, clip_description, notes],
    )

    edit_spec = _resolve_edit_spec(local_path, channel_slug)

    packet = build_gemini_check_packet(
        channel_name=channel_name,
        rulebook=rulebook,
        lead_notes=notes,
        clip_meta=clip_meta,
        skill_slug=channel_slug,
        spec_qc_block=build_spec_qc_block(edit_spec),
        approved_lessons=memory_ctx["approved_lessons"],
        top_hook_shapes=memory_ctx["top_hook_shapes"],
        unbacked_claim_warnings=fact_warnings,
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
async def upload_clip(clip_id: int):
    try:
        result, clip_out = await asyncio.to_thread(_perform_upload_sync, clip_id)
    except HTTPException:
        raise
    except TokenExpiredError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        lowered = str(exc).lower()
        code = 429 if "cap" in lowered or "quota" in lowered else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc

    return UploadOut(
        youtube_video_id=result["youtube_video_id"],
        thumbnail_applied=bool(result.get("thumbnail_applied")),
        probe=result.get("probe", {}),
        clip=clip_out,
    )


@router.post("/clips/{clip_id}/open-in-pulsecut")
def open_in_pulsecut(clip_id: int):
    """Detach the PulseCut editor NLE with the clip's .pulsecut timeline."""
    from editor.pipeline.pulsecut_engine import (
        compose_project_from_spec,
        resolve_binaries,
    )

    try:
        binaries = resolve_binaries()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = SessionLocal()
    try:
        clip = _get_clip(db, clip_id)
        local_path = clip.local_file_path
    finally:
        db.close()
    if not local_path:
        raise HTTPException(status_code=400, detail="Clip has no local MP4 to open.")

    work_root = (ROOT_DIR / "editor" / "work").resolve()
    specs_root = SPECS_DIR.resolve()
    stem = Path(local_path).stem
    project_path = (work_root / f"{stem}.pulsecut").resolve()
    if project_path.parent != work_root:
        raise HTTPException(status_code=400, detail="Invalid project path.")

    if not project_path.is_file():
        spec_path = (specs_root / f"{stem}.json").resolve()
        if spec_path.parent != specs_root or not spec_path.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"No PulseCut project or EditSpec found for {stem}.",
            )
        try:
            compose_project_from_spec(spec_path, project_path)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not compose project: {exc}") from exc

    env = dict(os.environ)
    env["PULSECUT_PROJECT"] = str(project_path)
    creation_flags = 0
    if os.name == "nt":
        creation_flags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    try:
        subprocess.Popen(
            [str(binaries["app"]), "editor", "--addr", "127.0.0.1:8756"],
            cwd=str(ROOT_DIR),
            env=env,
            creationflags=creation_flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not launch PulseCut: {exc}") from exc

    return {"status": "opened", "project_path": str(project_path)}


@router.get("/editor-templates")
def get_editor_templates():
    """Return all predefined Reels/Shorts templates and their deterministic smoothness rules."""
    from editor.pipeline.templates import list_templates

    return {"templates": list_templates()}

