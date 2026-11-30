"""Day-3 Hit-or-Flop Median Post-Mortem engine (100% local pure-Python math)."""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, ClipQueue, HookBank, OutlierLead
from app.schemas import (
    PostmortemBaselineOut,
    PostmortemClipResultOut,
    PostmortemOverviewOut,
    PostmortemRunOut,
)

UTC = timezone.utc
MATURITY_HOURS = 72.0
BASELINE_WINDOW = 30
MIN_BASELINE_CLIPS = 3
FLOP_MIN_MEDIAN_VIEWS = 500.0


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _age_hours(published_at: datetime | None, now: datetime) -> float:
    pub = _as_utc(published_at)
    if pub is None:
        return 0.0
    delta = now - pub
    return round(max(0.0, delta.total_seconds() / 3600.0), 1)


def _rate_per_1k(count: int, views: int) -> float:
    return (float(max(count, 0)) / float(max(views, 1))) * 1000.0


def _has_synced_metrics(clip: ClipQueue) -> bool:
    """True once a published clip has non-zero synced analytics (prevents false 0-view flops)."""
    return (
        int(clip.clip_views or 0) > 0
        or float(clip.clip_apv_pct or 0.0) > 0.0
        or int(clip.clip_shares or 0) > 0
        or int(clip.clip_likes or 0) > 0
    )


def compute_channel_baseline(
    clips: Sequence[ClipQueue],
    *,
    now: datetime | None = None,
) -> PostmortemBaselineOut:
    """Compute last-30 published clip medians excluding clips younger than 72 hours or unsynced."""
    ref_now = _as_utc(now) or datetime.now(UTC)
    cutoff = ref_now - timedelta(hours=MATURITY_HOURS)

    mature: list[ClipQueue] = []
    for clip in clips:
        if clip.status != "published":
            continue
        pub = _as_utc(clip.published_at)
        if pub is None or pub > cutoff:
            continue
        if not _has_synced_metrics(clip):
            continue
        mature.append(clip)

    mature.sort(
        key=lambda c: (_as_utc(c.published_at) or datetime.min.replace(tzinfo=UTC), c.id),
        reverse=True,
    )
    window = mature[:BASELINE_WINDOW]

    if not window:
        return PostmortemBaselineOut(
            sample_size=0,
            building_baseline=True,
            median_views=0.0,
            median_apv_pct=0.0,
            median_shares_per_1k=0.0,
            median_likes_per_1k=0.0,
        )

    views_list = [max(0, int(c.clip_views or 0)) for c in window]
    apv_list = [max(0.0, float(c.clip_apv_pct or 0.0)) for c in window]
    shares_1k_list = [_rate_per_1k(int(c.clip_shares or 0), int(c.clip_views or 0)) for c in window]
    likes_1k_list = [_rate_per_1k(int(c.clip_likes or 0), int(c.clip_views or 0)) for c in window]

    return PostmortemBaselineOut(
        sample_size=len(window),
        building_baseline=len(window) < MIN_BASELINE_CLIPS,
        median_views=round(float(statistics.median(views_list)), 2),
        median_apv_pct=round(float(statistics.median(apv_list)), 2),
        median_shares_per_1k=round(float(statistics.median(shares_1k_list)), 2),
        median_likes_per_1k=round(float(statistics.median(likes_1k_list)), 2),
    )


def classify_clip_against_baseline(
    *,
    views: int,
    shares: int,
    baseline: PostmortemBaselineOut,
) -> tuple[str, float, float, str]:
    """Classify a mature clip into hit | flop | neutral using channel median math."""
    times_normal = round(float(max(views, 0)) / max(float(baseline.median_views), 1.0), 2)
    clip_shares_1k = _rate_per_1k(shares, views)
    shares_vs_normal = (
        round(clip_shares_1k / max(float(baseline.median_shares_per_1k), 0.01), 2)
        if baseline.median_shares_per_1k > 0
        else 0.0
    )

    if baseline.sample_size < MIN_BASELINE_CLIPS:
        return (
            "neutral",
            times_normal,
            shares_vs_normal,
            f"Building baseline ({baseline.sample_size}/{MIN_BASELINE_CLIPS} mature clips).",
        )

    if times_normal >= 2.0 or shares_vs_normal >= 2.0:
        trigger = (
            f"{times_normal:.2f}x median views"
            if times_normal >= 2.0
            else f"{shares_vs_normal:.2f}x median shares/1k"
        )
        return ("hit", times_normal, shares_vs_normal, f"Outperformed baseline ({trigger}).")

    if times_normal <= 0.5 and baseline.median_views >= FLOP_MIN_MEDIAN_VIEWS:
        return (
            "flop",
            times_normal,
            shares_vs_normal,
            f"Underperformed baseline ({times_normal:.2f}x median views of {int(baseline.median_views):,}).",
        )

    return ("neutral", times_normal, shares_vs_normal, f"Within normal range ({times_normal:.2f}x median).")


def build_hit_remix_prompt(channel: Channel, clip: ClipQueue, times_normal: float) -> str:
    shape = clip.hook_shape or "proven winning hook"
    engine = clip.engine_used or ("hyperframes" if channel.slug == "bytecutsfm" else "pulsecut")
    lead_tag = clip.lead_id or clip.id
    return f"""CHANNEL: {channel.name} ({channel.slug})
WINNING CLIP: #{clip.id} — "{clip.title}" ({times_normal:.2f}x channel median | {clip.clip_views:,} views | {clip.clip_apv_pct:.1f}% APV)
WINNING HOOK SHAPE: {shape}
ENGINE USED: {engine}

TASK: Generate 3 Hook A/B Variants for this hit while keeping the body scenes (after the opening hook) 100% IDENTICAL:
1. VARIANT B (Number-First): Lead with the sharpest concrete number, dollar figure, speed, or timeframe in <= 9 words.
2. VARIANT C (Question): Open with a direct high-tension question that forces curiosity in <= 9 words.
3. VARIANT D (Outcome-First): Reveal the payoff or shocking end-state immediately in <= 9 words.

For each variant, output:
- HOOK_HEADLINE (<= 9 words, zero em-dashes, zero AI-slop filler)
- HOOK_SUBTEXT (optional, <= 7 words)
- FIRST_SPOKEN_LINE (1 crisp sentence, <= 2.8s spoken)

LOCAL REMIX COMMAND (0 API quota):
python editor/cli.py remix-hook --spec editor/specs/{channel.slug}_{lead_tag}.json --variant vB --hook-headline "<VARIANT B HEADLINE>" --hook-duration 2.6
"""


def build_flop_lesson_packet(
    channel: Channel,
    clip: ClipQueue,
    times_normal: float,
    baseline: PostmortemBaselineOut,
    top_hits: Sequence[ClipQueue],
) -> tuple[str, str]:
    hit_durations = [float(h.clip_duration_sec) for h in top_hits if (h.clip_duration_sec or 0) > 0]
    hit_apvs = [float(h.clip_apv_pct) for h in top_hits if (h.clip_apv_pct or 0) > 0]
    hit_shapes = [h.hook_shape for h in top_hits if h.hook_shape]
    hit_engines = [h.engine_used for h in top_hits if h.engine_used]

    med_hit_dur = round(statistics.median(hit_durations), 1) if hit_durations else 0.0
    med_hit_apv = round(statistics.median(hit_apvs), 1) if hit_apvs else baseline.median_apv_pct
    top_hit_lines = "\n".join(
        f"  - Clip #{h.id}: \"{h.title}\" | {h.times_normal:.2f}x | {h.clip_views:,} views | "
        f"APV {h.clip_apv_pct:.1f}% | dur {h.clip_duration_sec:.1f}s | shape='{h.hook_shape or 'n/a'}' | engine={h.engine_used or 'n/a'}"
        for h in top_hits
    ) or "  - No prior hits logged yet; comparing against channel 30-clip median."

    # Build a crisp concrete suggested lesson following the exact channel format.
    if med_hit_dur > 0 and (clip.clip_duration_sec or 0) > med_hit_dur + 8:
        action = f"stretched runtime to {clip.clip_duration_sec:.0f}s instead of our ~{med_hit_dur:.0f}s hit sweet spot"
        next_step = f"trim scripts tightly under {int(med_hit_dur + 5)}s before rendering"
    elif clip.hook_shape and hit_shapes and clip.hook_shape not in hit_shapes:
        action = f"opened with '{clip.hook_shape}' instead of our winning '{hit_shapes[0]}' shape"
        next_step = f"test '{hit_shapes[0]}' on the opening 2.5 seconds"
    else:
        action = f"used a {clip.engine_used or 'default'} opener on '{clip.title[:45]}'"
        next_step = "tighten the opening hook to <= 8 words with a clear numeric or tension anchor"

    suggested_lesson = (
        f"When we {action}, clip hit {times_normal:.2f}x median views "
        f"({clip.clip_views:,} views, {clip.clip_apv_pct:.1f}% APV vs {med_hit_apv:.1f}% benchmark). "
        f"Next: {next_step}."
    )

    packet = f"""CHANNEL: {channel.name} ({channel.slug})
FLOP CLIP: #{clip.id} — "{clip.title}"
PERFORMANCE: {clip.clip_views:,} views ({times_normal:.2f}x median of {int(baseline.median_views):,}) | APV: {clip.clip_apv_pct:.1f}% (median {baseline.median_apv_pct:.1f}%)
DURATION: {clip.clip_duration_sec:.1f}s | HOOK SHAPE: {clip.hook_shape or 'unspecified'} | ENGINE: {clip.engine_used or 'unspecified'}

TOP {len(top_hits)} RECENT CHANNEL HITS FOR COMPARISON:
{top_hit_lines}
Top-hit median duration: {med_hit_dur or 'n/a'}s | Top-hit median APV: {med_hit_apv:.1f}%
Common hit engines: {', '.join(sorted(set(hit_engines))) or 'n/a'}

TASK: Write ONE concise, falsifiable channel lesson in this exact format:
"When we [action], [measured outcome (numbers)]. Next: [single concrete change]."

DRAFT SUGGESTION:
{suggested_lesson}
"""
    return packet, suggested_lesson


def _ensure_own_hit_in_hook_bank(db: Session, clip: ClipQueue, times_normal: float) -> int:
    existing = db.scalar(
        select(HookBank).where(
            HookBank.channel_id == clip.channel_id,
            HookBank.clip_id == clip.id,
        )
    )
    if existing is not None:
        existing.is_own_hit = True
        existing.views = max(int(existing.views or 0), int(clip.clip_views or 0))
        existing.outlier_ratio = max(float(existing.outlier_ratio or 0.0), float(times_normal))
        if clip.hook_shape and not existing.hook_shape:
            existing.hook_shape = clip.hook_shape
        return existing.id

    lead = db.get(OutlierLead, clip.lead_id) if clip.lead_id else None
    source_url = (
        f"https://www.youtube.com/shorts/{clip.youtube_video_id}"
        if clip.youtube_video_id
        else (lead.source_url if lead else "")
    )
    first_spoken = ""
    if lead and lead.transcript_or_notes:
        for line in lead.transcript_or_notes.splitlines():
            if line.strip():
                first_spoken = line.strip()
                break

    row = HookBank(
        channel_id=clip.channel_id,
        lead_id=clip.lead_id,
        clip_id=clip.id,
        source_url=source_url[:500],
        first_spoken_line=first_spoken,
        on_screen_hook=(clip.title or "")[:200],
        hook_shape=(clip.hook_shape or (lead.hook_breakdown.splitlines()[0].strip() if lead and lead.hook_breakdown else ""))[:160],
        format_type="talking_head",
        duration_sec=float(clip.clip_duration_sec or (lead.duration_sec if lead else 0.0) or 0.0),
        views=int(clip.clip_views or 0),
        outlier_ratio=float(times_normal),
        is_own_hit=True,
    )
    db.add(row)
    db.flush()
    return row.id


def _top_recent_hits(db: Session, channel_id: int, exclude_clip_id: int | None = None) -> list[ClipQueue]:
    stmt = (
        select(ClipQueue)
        .where(
            ClipQueue.channel_id == channel_id,
            ClipQueue.status == "published",
            ClipQueue.postmortem_status == "hit",
        )
        .order_by(ClipQueue.times_normal.desc(), ClipQueue.published_at.desc(), ClipQueue.id.desc())
        .limit(6)
    )
    rows = db.scalars(stmt).all()
    if exclude_clip_id is not None:
        rows = [r for r in rows if r.id != exclude_clip_id]
    return rows[:5]


def _serialize_clip_result(
    channel: Channel,
    clip: ClipQueue,
    *,
    baseline: PostmortemBaselineOut,
    top_hits: Sequence[ClipQueue],
    now: datetime,
    status_override: str | None = None,
    times_normal_override: float | None = None,
    shares_vs_normal_override: float | None = None,
    note: str = "",
    auto_logged_hook_id: int | None = None,
) -> PostmortemClipResultOut:
    status = status_override or clip.postmortem_status or "pending"
    times_normal = (
        times_normal_override
        if times_normal_override is not None
        else float(clip.times_normal or 0.0)
    )
    if shares_vs_normal_override is not None:
        shares_vs_normal = shares_vs_normal_override
    else:
        clip_shares_1k = _rate_per_1k(int(clip.clip_shares or 0), int(clip.clip_views or 0))
        shares_vs_normal = (
            round(clip_shares_1k / max(float(baseline.median_shares_per_1k), 0.01), 2)
            if baseline.median_shares_per_1k > 0
            else 0.0
        )

    remix_prompt: str | None = None
    lesson_packet: str | None = None
    suggested_lesson: str | None = None
    if status == "hit":
        remix_prompt = build_hit_remix_prompt(channel, clip, times_normal)
    elif status == "flop":
        lesson_packet, suggested_lesson = build_flop_lesson_packet(
            channel, clip, times_normal, baseline, top_hits
        )

    return PostmortemClipResultOut(
        clip_id=clip.id,
        title=clip.title,
        youtube_video_id=clip.youtube_video_id,
        published_at=clip.published_at,
        age_hours=_age_hours(clip.published_at, now),
        views=int(clip.clip_views or 0),
        apv_pct=float(clip.clip_apv_pct or 0.0),
        shares=int(clip.clip_shares or 0),
        likes=int(clip.clip_likes or 0),
        duration_sec=float(clip.clip_duration_sec or 0.0),
        hook_shape=clip.hook_shape or "",
        engine_used=clip.engine_used or "",
        postmortem_status=status,  # type: ignore[arg-type]
        times_normal=round(float(times_normal), 2),
        shares_vs_normal=round(float(shares_vs_normal), 2),
        note=note,
        auto_logged_hook_id=auto_logged_hook_id,
        remix_prompt=remix_prompt,
        lesson_draft_packet=lesson_packet,
        suggested_lesson_text=suggested_lesson,
    )


def run_channel_postmortem(
    db: Session,
    channel: Channel,
    *,
    force_clip_id: int | None = None,
    now: datetime | None = None,
) -> PostmortemRunOut:
    """Evaluate all mature (>= 72h) pending published clips for a channel."""
    ref_now = _as_utc(now) or datetime.now(UTC)
    cutoff = ref_now - timedelta(hours=MATURITY_HOURS)

    all_published = db.scalars(
        select(ClipQueue)
        .where(
            ClipQueue.channel_id == channel.id,
            ClipQueue.status == "published",
        )
        .order_by(ClipQueue.published_at.desc(), ClipQueue.id.desc())
    ).all()

    baseline = compute_channel_baseline(all_published, now=ref_now)

    targets: list[ClipQueue] = []
    if force_clip_id is not None:
        forced = next((c for c in all_published if c.id == force_clip_id), None)
        if forced is not None:
            targets.append(forced)
    else:
        for clip in all_published:
            pub = _as_utc(clip.published_at)
            if pub is not None and pub <= cutoff and (clip.postmortem_status or "pending") == "pending":
                targets.append(clip)

    results: list[PostmortemClipResultOut] = []
    hits_count = 0
    flops_count = 0
    neutrals_count = 0

    for clip in targets:
        if not _has_synced_metrics(clip):
            # Never falsely classify an unsynced 0-view upload as a flop; keep pending until synced.
            continue

        classification, times_normal, shares_vs_normal, note = classify_clip_against_baseline(
            views=int(clip.clip_views or 0),
            shares=int(clip.clip_shares or 0),
            baseline=baseline,
        )
        clip.postmortem_status = classification
        clip.times_normal = times_normal

        auto_hook_id: int | None = None
        if classification == "hit":
            hits_count += 1
            auto_hook_id = _ensure_own_hit_in_hook_bank(db, clip, times_normal)
        elif classification == "flop":
            flops_count += 1
        else:
            neutrals_count += 1

        top_hits = _top_recent_hits(db, channel.id, exclude_clip_id=clip.id)
        results.append(
            _serialize_clip_result(
                channel,
                clip,
                baseline=baseline,
                top_hits=top_hits,
                now=ref_now,
                status_override=classification,
                times_normal_override=times_normal,
                shares_vs_normal_override=shares_vs_normal,
                note=note,
                auto_logged_hook_id=auto_hook_id,
            )
        )

    db.commit()

    return PostmortemRunOut(
        channel_id=channel.id,
        channel_name=channel.name,
        baseline=baseline,
        evaluated_count=len(results),
        hits_count=hits_count,
        flops_count=flops_count,
        neutrals_count=neutrals_count,
        results=results,
    )


def get_channel_postmortem_overview(
    db: Session,
    channel: Channel,
    *,
    now: datetime | None = None,
) -> PostmortemOverviewOut:
    """Return baseline, ready-for-review (>= 72h pending), and recently evaluated clips."""
    ref_now = _as_utc(now) or datetime.now(UTC)
    cutoff = ref_now - timedelta(hours=MATURITY_HOURS)

    all_published = db.scalars(
        select(ClipQueue)
        .where(
            ClipQueue.channel_id == channel.id,
            ClipQueue.status == "published",
        )
        .order_by(ClipQueue.published_at.desc(), ClipQueue.id.desc())
    ).all()

    baseline = compute_channel_baseline(all_published, now=ref_now)
    top_hits = _top_recent_hits(db, channel.id)

    ready_for_review: list[PostmortemClipResultOut] = []
    recent_evaluated: list[PostmortemClipResultOut] = []

    for clip in all_published:
        pub = _as_utc(clip.published_at)
        status = clip.postmortem_status or "pending"
        if status == "pending":
            if pub is not None and pub <= cutoff:
                pending_note = (
                    "Ready for Day-3 check (>= 72h since publish)."
                    if _has_synced_metrics(clip)
                    else "Awaiting YouTube Analytics sync (views = 0) — click Sync before Day-3 check."
                )
                ready_for_review.append(
                    _serialize_clip_result(
                        channel,
                        clip,
                        baseline=baseline,
                        top_hits=top_hits,
                        now=ref_now,
                        note=pending_note,
                    )
                )
        elif status in {"hit", "flop", "neutral"} and len(recent_evaluated) < 12:
            recent_evaluated.append(
                _serialize_clip_result(
                    channel,
                    clip,
                    baseline=baseline,
                    top_hits=[h for h in top_hits if h.id != clip.id][:5],
                    now=ref_now,
                )
            )

    return PostmortemOverviewOut(
        channel_id=channel.id,
        channel_name=channel.name,
        channel_slug=channel.slug,
        baseline=baseline,
        ready_for_review=ready_for_review,
        recent_evaluated=recent_evaluated,
    )
