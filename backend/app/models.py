from datetime import datetime
from sqlalchemy import String, Integer, Float, Boolean, Text, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    niche_category: Mapped[str] = mapped_column(String(80))
    youtube_channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_daily_uploads: Mapped[int] = mapped_column(Integer, default=1)
    slot_1_time: Mapped[str] = mapped_column(String(5), default="09:00")
    slot_2_time: Mapped[str] = mapped_column(String(5), default="20:00")
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    gemini_rulebook: Mapped[str] = mapped_column(Text, default="")
    token_file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_authenticated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    leads = relationship("OutlierLead", back_populates="channel", cascade="all, delete-orphan")
    clips = relationship("ClipQueue", back_populates="channel", cascade="all, delete-orphan")
    campaigns = relationship("Campaign", back_populates="channel", cascade="all, delete-orphan")
    metrics = relationship("DailyMetric", back_populates="channel", cascade="all, delete-orphan")


class OutlierLead(Base):
    __tablename__ = "outlier_leads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    platform: Mapped[str] = mapped_column(String(32), default="youtube_shorts")
    source_url: Mapped[str] = mapped_column(String(500), unique=True)
    source_title: Mapped[str] = mapped_column(String(300))
    creator_name: Mapped[str] = mapped_column(String(120), default="")
    creator_subscribers: Mapped[int] = mapped_column(Integer, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)
    outlier_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    transcript_or_notes: Mapped[str] = mapped_column(Text, default="")
    hook_breakdown: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="new")  # new|saved|promoted|dismissed
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    channel = relationship("Channel", back_populates="leads")


class ClipQueue(Base):
    __tablename__ = "clips_queue"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("outlier_leads.id"), nullable=True)
    local_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    title: Mapped[str] = mapped_column(String(100), default="")
    description: Mapped[str] = mapped_column(Text, default="#Shorts")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    category_id: Mapped[str] = mapped_column(String(10), default="22")
    privacy_status: Mapped[str] = mapped_column(String(20), default="public")
    scheduled_publish_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gemini_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gemini_verdict: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|revise
    gemini_notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="draft")  # draft|ready_for_gemini|approved|uploading|published|failed
    youtube_video_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    channel = relationship("Channel", back_populates="clips")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    platform_name: Mapped[str] = mapped_column(String(80))
    campaign_name: Mapped[str] = mapped_column(String(160))
    cpm_rate_usd: Mapped[float] = mapped_column(Float, default=1.0)
    eligible_geos: Mapped[str] = mapped_column(String(160), default="US, UK, CA, AU")
    min_views_threshold: Mapped[int] = mapped_column(Integer, default=1000)
    per_clip_cap_usd: Mapped[float] = mapped_column(Float, default=100.0)
    total_budget_status: Mapped[str] = mapped_column(String(20), default="healthy")  # healthy|low|ended
    tracked_views: Mapped[int] = mapped_column(Integer, default=0)
    estimated_earnings_usd: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")

    channel = relationship("Channel", back_populates="campaigns")


class DailyMetric(Base):
    __tablename__ = "daily_metrics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"))
    date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    views: Mapped[int] = mapped_column(Integer, default=0)
    estimated_minutes_watched: Mapped[float] = mapped_column(Float, default=0.0)
    avg_view_duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    avg_percentage_viewed: Mapped[float] = mapped_column(Float, default=0.0)
    subscribers_gained: Mapped[int] = mapped_column(Integer, default=0)
    tier1_geo_share_pct: Mapped[float] = mapped_column(Float, default=0.0)
    # Optional manual log fields from YouTube Studio (not exposed by Analytics v2 API)
    studio_returning_viewers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    studio_stayed_to_watch_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    channel = relationship("Channel", back_populates="metrics")


class QuotaUsageLog(Base):
    __tablename__ = "quota_usage_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    date_pt: Mapped[str] = mapped_column(String(10), index=True)  # Pacific Time date YYYY-MM-DD
    uploads_used: Mapped[int] = mapped_column(Integer, default=0)
    searches_used: Mapped[int] = mapped_column(Integer, default=0)
    general_units_used: Mapped[int] = mapped_column(Integer, default=0)
