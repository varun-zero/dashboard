from __future__ import annotations

import asyncio
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db, get_quota_row, pacific_today, record_quota_usage
from app.models import Campaign, Channel, ClipQueue, DailyMetric, OutlierLead, QuotaUsageLog
from app.schemas import (
    ChannelActivityOut,
    ChannelActivityPointOut,
    ChannelSummary,
    MetricOut,
    OverviewOut,
    OverviewTotals,
    PostmortemOverviewOut,
    PostmortemRunIn,
    PostmortemRunOut,
    QuotaOut,
    StudioEntryIn,
    StudioUpdateIn,
    SyncIn,
    SyncOut,
)
from app.services.postmortem import get_channel_postmortem_overview, run_channel_postmortem
from app.services.youtube_auth import TokenExpiredError
from app.services.youtube_stats import fetch_recent_analytics, sync_channel_identity

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _get_metric(db: Session, metric_id: int) -> DailyMetric:
    metric = db.get(DailyMetric, metric_id)
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric row not found")
    return metric


def _count(db: Session, model, *conditions) -> int:
    query = select(func.count(model.id))
    for condition in conditions:
        query = query.where(condition)
    return db.scalar(query) or 0


@router.get("/quota", response_model=QuotaOut)
def get_quota(db: Session = Depends(get_db)):
    row = get_quota_row(db)
    return QuotaOut(
        date_pt=row.date_pt,
        uploads_used=row.uploads_used,
        searches_used=row.searches_used,
        general_units_used=row.general_units_used,
        upload_limit=settings.DAILY_UPLOAD_QUOTA,
        search_limit=settings.DAILY_SEARCH_QUOTA,
        general_limit=settings.DAILY_GENERAL_QUOTA,
        uploads_remaining=max(0, settings.DAILY_UPLOAD_QUOTA - row.uploads_used),
        searches_remaining=max(0, settings.DAILY_SEARCH_QUOTA - row.searches_used),
        general_remaining=max(0, settings.DAILY_GENERAL_QUOTA - row.general_units_used),
    )


@router.get("/quota/history")
def quota_history(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(QuotaUsageLog).order_by(QuotaUsageLog.date_pt.desc()).limit(7)
    ).all()
    return [
        {
            "date_pt": row.date_pt,
            "uploads_used": row.uploads_used,
            "searches_used": row.searches_used,
            "general_units_used": row.general_units_used,
        }
        for row in rows
    ]


@router.get("/summary", response_model=OverviewOut)
def summary(db: Session = Depends(get_db)):
    channels = db.scalars(select(Channel).order_by(Channel.id)).all()
    summaries: list[ChannelSummary] = []
    totals = OverviewTotals()

    for channel in channels:
        latest = db.scalar(
            select(DailyMetric)
            .where(DailyMetric.channel_id == channel.id)
            .order_by(DailyMetric.date.desc(), DailyMetric.id.desc())
        )
        leads_new = _count(
            db, OutlierLead,
            OutlierLead.channel_id == channel.id,
            OutlierLead.status == "new",
        )
        clips_total = _count(db, ClipQueue, ClipQueue.channel_id == channel.id)
        clips_scheduled = _count(
            db, ClipQueue,
            ClipQueue.channel_id == channel.id,
            ClipQueue.scheduled_publish_at.is_not(None),
            ClipQueue.status != "published",
        )
        clips_published = _count(
            db, ClipQueue,
            ClipQueue.channel_id == channel.id,
            ClipQueue.status == "published",
        )
        active_campaigns = _count(
            db, Campaign,
            Campaign.channel_id == channel.id,
            Campaign.total_budget_status != "ended",
        )
        earnings = db.scalar(
            select(func.coalesce(func.sum(Campaign.estimated_earnings_usd), 0.0)).where(
                Campaign.channel_id == channel.id
            )
        ) or 0.0

        summaries.append(
            ChannelSummary(
                channel=channel,
                latest_metric=latest,
                leads_new=leads_new,
                clips_total=clips_total,
                clips_scheduled=clips_scheduled,
                clips_published=clips_published,
                active_campaigns=active_campaigns,
                estimated_earnings_usd=round(float(earnings), 2),
            )
        )
        totals.leads_total += _count(db, OutlierLead, OutlierLead.channel_id == channel.id)
        totals.leads_new += leads_new
        totals.clips_total += clips_total
        totals.clips_published += clips_published
        totals.campaigns_total += _count(db, Campaign, Campaign.channel_id == channel.id)
        totals.estimated_earnings_usd += float(earnings)

    totals.channels_total = len(channels)
    totals.channels_connected = sum(1 for c in channels if c.is_authenticated)
    totals.estimated_earnings_usd = round(totals.estimated_earnings_usd, 2)
    return OverviewOut(channels=summaries, totals=totals)


@router.get("/metrics", response_model=list[MetricOut])
def list_metrics(channel_id: int | None = None, days: int | None = None, db: Session = Depends(get_db)):
    query = select(DailyMetric)
    if channel_id is not None:
        query = query.where(DailyMetric.channel_id == channel_id)
    if days is not None:
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        query = query.where(DailyMetric.date >= cutoff)
    return db.scalars(query.order_by(DailyMetric.date.desc(), DailyMetric.id.desc())).all()


@router.post("/sync", response_model=SyncOut)
async def sync_metrics(payload: SyncIn):
    db = SessionLocal()
    try:
        channel = _get_channel(db, payload.channel_id)
        if not channel.is_authenticated:
            raise HTTPException(status_code=400, detail="Connect this channel before syncing metrics.")
        slug = channel.slug
    finally:
        db.close()

    def _fetch_remote() -> tuple[dict, dict]:
        identity = sync_channel_identity(slug)  # channels.list = 1 unit
        data = fetch_recent_analytics(slug, payload.days)  # 2 reports.query = 2 units
        return identity, data

    try:
        identity, data = await asyncio.to_thread(_fetch_remote)
    except TokenExpiredError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    db = SessionLocal()
    try:
        channel = _get_channel(db, payload.channel_id)
        channel.youtube_channel_id = identity["youtube_channel_id"]
        synced = 0
        for row in data.get("daily_rows", []):
            try:
                day = str(row[0])[:10]
                metric = db.scalar(
                    select(DailyMetric).where(
                        DailyMetric.channel_id == channel.id, DailyMetric.date == day
                    )
                )
                if metric is None:
                    metric = DailyMetric(channel_id=channel.id, date=day)
                    db.add(metric)
                metric.views = int(row[1] or 0)
                metric.estimated_minutes_watched = float(row[2] or 0)
                metric.avg_view_duration_sec = float(row[3] or 0)
                metric.avg_percentage_viewed = float(row[4] or 0)
                metric.subscribers_gained = int(row[5] or 0)
                metric.tier1_geo_share_pct = float(data.get("tier1_geo_share_pct") or 0)
                synced += 1
            except (ValueError, IndexError, TypeError):
                continue

        db.commit()
        record_quota_usage(db, general=3)
        db.refresh(channel)

        latest = db.scalar(
            select(DailyMetric)
            .where(DailyMetric.channel_id == channel.id)
            .order_by(DailyMetric.date.desc(), DailyMetric.id.desc())
        )
        return SyncOut(
            channel=channel,
            synced_rows=synced,
            tier1_geo_share_pct=float(data.get("tier1_geo_share_pct") or 0),
            latest_metric=latest,
        )
    finally:
        db.close()


@router.post("/studio-entry", response_model=MetricOut)
def studio_entry(payload: StudioEntryIn, db: Session = Depends(get_db)):
    """Manual YouTube Studio fields that Analytics v2 does not expose."""
    _get_channel(db, payload.channel_id)
    metric = db.scalar(
        select(DailyMetric).where(
            DailyMetric.channel_id == payload.channel_id,
            DailyMetric.date == payload.date,
        )
    )
    if metric is None:
        metric = DailyMetric(channel_id=payload.channel_id, date=payload.date)
        db.add(metric)
    metric.studio_returning_viewers = payload.returning_viewers
    metric.studio_stayed_to_watch_pct = payload.stayed_to_watch_pct
    db.commit()
    db.refresh(metric)
    return metric


@router.patch("/metrics/{metric_id}/studio", response_model=MetricOut)
def update_studio(metric_id: int, payload: StudioUpdateIn, db: Session = Depends(get_db)):
    metric = _get_metric(db, metric_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(metric, key, value)
    db.commit()
    db.refresh(metric)
    return metric


@router.get("/today")
def today():
    return {"date_pt": pacific_today()}


@router.get("/{channel_id}/postmortem", response_model=PostmortemOverviewOut)
def get_postmortem_overview(channel_id: int, db: Session = Depends(get_db)):
    channel = _get_channel(db, channel_id)
    return get_channel_postmortem_overview(db, channel)


@router.post("/{channel_id}/run-postmortem", response_model=PostmortemRunOut)
def run_postmortem(
    channel_id: int,
    payload: PostmortemRunIn | None = None,
    db: Session = Depends(get_db),
):
    channel = _get_channel(db, channel_id)
    force_clip_id = payload.force_clip_id if payload else None
    return run_channel_postmortem(db, channel, force_clip_id=force_clip_id)


def build_channel_activity_series(
    channel_id: int,
    metrics: list[DailyMetric],
    published_clips: list[ClipQueue],
    *,
    days: int = 30,
    end_date: date | None = None,
) -> ChannelActivityOut:
    """Build a contiguous daily series of publication counts and views for the last N days."""
    today_date = end_date or date.today()
    start_date = today_date - timedelta(days=days - 1)
    day_keys = [(start_date + timedelta(days=offset)).isoformat() for offset in range(days)]
    key_set = set(day_keys)

    views_by_day: dict[str, int] = {}
    for row in metrics:
        day = str(row.date or "")[:10]
        if day in key_set:
            views_by_day[day] = max(0, int(row.views or 0))

    pubs_by_day: dict[str, int] = {k: 0 for k in day_keys}
    clip_views_by_day: dict[str, int] = {k: 0 for k in day_keys}
    for clip in published_clips:
        if clip.status != "published" or clip.published_at is None:
            continue
        day = clip.published_at.date().isoformat()
        if day in key_set:
            pubs_by_day[day] += 1
            clip_views_by_day[day] += max(0, int(clip.clip_views or 0))

    points: list[ChannelActivityPointOut] = []
    total_views = 0
    total_published = 0
    for day in day_keys:
        day_views = views_by_day[day] if day in views_by_day else clip_views_by_day[day]
        day_pubs = pubs_by_day[day]
        total_views += day_views
        total_published += day_pubs
        points.append(
            ChannelActivityPointOut(
                date=day,
                views=day_views,
                published_count=day_pubs,
            )
        )

    return ChannelActivityOut(
        channel_id=channel_id,
        days=days,
        total_views=total_views,
        total_published=total_published,
        points=points,
    )


@router.get("/{channel_id}/activity", response_model=ChannelActivityOut)
def get_channel_activity(
    channel_id: int,
    days: int = Query(default=30, ge=7, le=90),
    db: Session = Depends(get_db),
):
    _get_channel(db, channel_id)
    today_date = date.today()
    cutoff = (today_date - timedelta(days=days - 1)).isoformat()

    metrics = db.scalars(
        select(DailyMetric).where(
            DailyMetric.channel_id == channel_id,
            DailyMetric.date >= cutoff,
        )
    ).all()
    published_clips = db.scalars(
        select(ClipQueue).where(
            ClipQueue.channel_id == channel_id,
            ClipQueue.status == "published",
            ClipQueue.published_at.is_not(None),
        )
    ).all()

    return build_channel_activity_series(
        channel_id,
        metrics,
        published_clips,
        days=days,
        end_date=today_date,
    )
