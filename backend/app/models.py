from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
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
    hooks = relationship("HookBank", back_populates="channel", cascade="all, delete-orphan")
    content_topics = relationship("ContentMap", back_populates="channel", cascade="all, delete-orphan")
    lessons = relationship("ChannelLesson", back_populates="channel", cascade="all, delete-orphan")


class OutlierLead(Base):
    __tablename__ = "outlier_leads"
    __table_args__ = (
        Index("ix_outlier_leads_channel_status", "channel_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    platform: Mapped[str] = mapped_column(String(32), default="youtube_shorts")
    source_url: Mapped[str] = mapped_column(String(500), unique=True)
    video_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    source_title: Mapped[str] = mapped_column(String(300))
    creator_name: Mapped[str] = mapped_column(String(120), default="")
    creator_subscribers: Mapped[int] = mapped_column(Integer, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)
    views_per_day: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    outlier_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    clip_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    clip_score_reasons_json: Mapped[str] = mapped_column(Text, default="[]")
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    upload_date: Mapped[str] = mapped_column(String(16), default="")  # YYYY-MM-DD
    hashtags_json: Mapped[str] = mapped_column(Text, default="[]")
    source_mode: Mapped[str] = mapped_column(String(32), default="search")  # hashtag|search|channel_shorts|url
    thumbnail_url: Mapped[str] = mapped_column(String(500), default="")
    is_short: Mapped[bool] = mapped_column(Boolean, default=True)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    transcript_or_notes: Mapped[str] = mapped_column(Text, default="")
    hook_breakdown: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)  # new|saved|promoted|dismissed
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    channel = relationship("Channel", back_populates="leads")


class ClipQueue(Base):
    __tablename__ = "clips_queue"
    __table_args__ = (
        Index("ix_clips_queue_channel_status", "channel_id", "status"),
        Index("ix_clips_queue_channel_postmortem", "channel_id", "postmortem_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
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
    postmortem_status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|hit|flop|neutral
    times_normal: Mapped[float] = mapped_column(Float, default=0.0)
    hook_shape: Mapped[str] = mapped_column(String(160), default="")
    engine_used: Mapped[str] = mapped_column(String(24), default="")
    parent_clip_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clip_views: Mapped[int] = mapped_column(Integer, default=0)
    clip_apv_pct: Mapped[float] = mapped_column(Float, default=0.0)
    clip_shares: Mapped[int] = mapped_column(Integer, default=0)
    clip_likes: Mapped[int] = mapped_column(Integer, default=0)
    clip_duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    channel = relationship("Channel", back_populates="clips")


class HookBank(Base):
    __tablename__ = "hook_bank"
    __table_args__ = (
        Index("ix_hook_bank_channel_ratio", "channel_id", "outlier_ratio"),
        Index("ix_hook_bank_channel_shape", "channel_id", "hook_shape"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("outlier_leads.id"), nullable=True)
    clip_id: Mapped[int | None] = mapped_column(ForeignKey("clips_queue.id"), nullable=True)
    source_url: Mapped[str] = mapped_column(String(500), default="")
    first_spoken_line: Mapped[str] = mapped_column(Text, default="")
    on_screen_hook: Mapped[str] = mapped_column(String(200), default="")
    hook_shape: Mapped[str] = mapped_column(String(160), default="")
    format_type: Mapped[str] = mapped_column(String(40), default="talking_head")  # talking_head|debate|explainer|list|story|demo
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    views: Mapped[int] = mapped_column(Integer, default=0)
    outlier_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    is_own_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    channel = relationship("Channel", back_populates="hooks")


class ContentMap(Base):
    __tablename__ = "content_map"
    __table_args__ = (
        Index("ix_content_map_channel_status", "channel_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    theme: Mapped[str] = mapped_column(String(80), default="General")
    topic: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(24), default="worked_for_others")  # worked_for_others|in_progress|made_by_you|skip
    outlier_count: Mapped[int] = mapped_column(Integer, default=1)
    best_hook_shape: Mapped[str] = mapped_column(String(160), default="")
    recommended_engine: Mapped[str] = mapped_column(String(24), default="remotion")  # remotion|hyperframes
    last_clip_id: Mapped[int | None] = mapped_column(ForeignKey("clips_queue.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    channel = relationship("Channel", back_populates="content_topics")


class ChannelLesson(Base):
    __tablename__ = "channel_lessons"
    __table_args__ = (
        Index("ix_channel_lessons_channel_status_created", "channel_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
    lesson_text: Mapped[str] = mapped_column(Text)
    evidence_clip_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    evidence_count: Mapped[int] = mapped_column(Integer, default=1)
    confidence: Mapped[str] = mapped_column(String(20), default="hunch")  # hunch|validated
    status: Mapped[str] = mapped_column(String(20), default="pending_approval")  # pending_approval|approved|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    channel = relationship("Channel", back_populates="lessons")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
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
    __table_args__ = (
        Index("ix_daily_metrics_channel_date", "channel_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id"), index=True)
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
    date_pt: Mapped[str] = mapped_column(String(10), unique=True, index=True)  # Pacific Time date YYYY-MM-DD
    uploads_used: Mapped[int] = mapped_column(Integer, default=0)
    searches_used: Mapped[int] = mapped_column(Integer, default=0)
    general_units_used: Mapped[int] = mapped_column(Integer, default=0)
