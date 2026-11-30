import json
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, computed_field


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- channels ---

class ChannelBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=80)
    niche_category: str = Field(default="General", max_length=80)
    youtube_channel_id: str | None = None
    target_daily_uploads: int = Field(default=1, ge=1, le=2)
    slot_1_time: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    slot_2_time: str = Field(default="20:00", pattern=r"^\d{2}:\d{2}$")
    timezone: str = Field(default="America/New_York", max_length=64)
    gemini_rulebook: str = ""


class ChannelCreate(ChannelBase):
    pass


class ChannelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    niche_category: str | None = None
    youtube_channel_id: str | None = None
    target_daily_uploads: int | None = Field(default=None, ge=1, le=2)
    slot_1_time: str | None = None
    slot_2_time: str | None = None
    timezone: str | None = None
    gemini_rulebook: str | None = None


class ChannelOut(ORMBase):
    id: int
    name: str
    slug: str
    niche_category: str
    youtube_channel_id: str | None
    target_daily_uploads: int
    slot_1_time: str
    slot_2_time: str
    timezone: str
    gemini_rulebook: str
    token_file_path: str | None
    is_authenticated: bool
    created_at: datetime


class CredentialStatusOut(BaseModel):
    client_secrets_present: bool
    client_secrets_path: str
    client_type: str | None = None  # "web" or "installed" when the file parses
    oauth_redirect_uri: str
    connected_channels: int


# ---------------------------------------------------------------- research ---

class LeadOut(ORMBase):
    id: int
    channel_id: int
    platform: str
    source_url: str
    source_title: str
    creator_name: str
    creator_subscribers: int
    views: int
    outlier_ratio: float
    duration_sec: int
    transcript_or_notes: str
    hook_breakdown: str
    status: str
    discovered_at: datetime


class LeadUpdate(BaseModel):
    source_title: str | None = None
    transcript_or_notes: str | None = None
    hook_breakdown: str | None = None
    status: str | None = Field(default=None, pattern=r"^(new|saved|promoted|dismissed)$")


class ScanRequest(BaseModel):
    channel_id: int
    query: str | None = None
    max_results: int = Field(default=15, ge=1, le=50)
    min_ratio: float = Field(default=2.0, ge=0.0)


class InspectRequest(BaseModel):
    channel_id: int
    url: str = Field(min_length=8)


class ActionOut(BaseModel):
    ok: bool = True
    message: str
    id: int | None = None
    count: int | None = None


# ------------------------------------------------------------------ queue ---

class ClipOut(ORMBase):
    id: int
    channel_id: int
    lead_id: int | None
    local_file_path: str | None
    thumbnail_path: str | None
    title: str
    description: str
    tags_json: str
    category_id: str
    privacy_status: str
    scheduled_publish_at: str | None
    gemini_score: int | None
    gemini_verdict: str
    gemini_notes: str
    status: str
    youtube_video_id: str | None
    error_log: str | None
    created_at: datetime
    published_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def contact_sheet_url(self) -> str | None:
        if not self.local_file_path:
            return None
        path = Path(self.local_file_path)
        sheet = path.with_name(f"{path.stem}_contact_sheet.jpg")
        return f"/media/{quote(sheet.name)}" if sheet.is_file() else None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def tags(self) -> list[str]:
        try:
            value = json.loads(self.tags_json or "[]")
            return value if isinstance(value, list) else []
        except (ValueError, TypeError):
            return []


class ClipUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    category_id: str | None = None
    privacy_status: str | None = None
    scheduled_publish_at: str | None = None
    gemini_score: int | None = None
    gemini_verdict: str | None = None
    gemini_notes: str | None = None
    status: str | None = None
    thumbnail_path: str | None = None


class AttachRequest(BaseModel):
    channel_id: int
    file_name: str
    lead_id: int | None = None


class LocalFileOut(BaseModel):
    file_name: str
    size_bytes: int
    modified_at: str
    media_url: str
    contact_sheet_url: str | None = None


class MediaProbeOut(BaseModel):
    width: int
    height: int
    duration_sec: float
    fps: float | None = None
    is_short_eligible: bool


class GeminiPacketOut(BaseModel):
    packet: str


class GeminiVerdictIn(BaseModel):
    raw_text: str = Field(min_length=4)


class UploadOut(BaseModel):
    youtube_video_id: str
    thumbnail_applied: bool
    probe: dict[str, Any]
    clip: ClipOut


# -------------------------------------------------------------- campaigns ---

class CampaignBase(BaseModel):
    platform_name: str = "YouTube Shorts"
    campaign_name: str = Field(min_length=1, max_length=160)
    cpm_rate_usd: float = Field(default=1.0, ge=0.0)
    eligible_geos: str = "US, UK, CA, AU"
    min_views_threshold: int = Field(default=1000, ge=0)
    per_clip_cap_usd: float = Field(default=100.0, ge=0.0)
    total_budget_status: str = Field(default="healthy", pattern=r"^(healthy|low|ended)$")
    tracked_views: int = Field(default=0, ge=0)
    estimated_earnings_usd: float = Field(default=0.0, ge=0.0)
    notes: str = ""


class CampaignCreate(CampaignBase):
    channel_id: int


class CampaignUpdate(BaseModel):
    platform_name: str | None = None
    campaign_name: str | None = None
    cpm_rate_usd: float | None = Field(default=None, ge=0.0)
    eligible_geos: str | None = None
    min_views_threshold: int | None = Field(default=None, ge=0)
    per_clip_cap_usd: float | None = Field(default=None, ge=0.0)
    total_budget_status: str | None = None
    tracked_views: int | None = Field(default=None, ge=0)
    estimated_earnings_usd: float | None = Field(default=None, ge=0.0)
    notes: str | None = None


class CampaignOut(ORMBase):
    id: int
    channel_id: int
    platform_name: str
    campaign_name: str
    cpm_rate_usd: float
    eligible_geos: str
    min_views_threshold: int
    per_clip_cap_usd: float
    total_budget_status: str
    tracked_views: int
    estimated_earnings_usd: float
    notes: str


class TrackViewsIn(BaseModel):
    tracked_views: int = Field(ge=0)


class GeoCheckOut(BaseModel):
    country: str
    eligible: bool
    eligible_geos: str
    tier1: bool


# ---------------------------------------------------------------- analytics --

class QuotaOut(BaseModel):
    date_pt: str
    uploads_used: int
    searches_used: int
    general_units_used: int
    upload_limit: int
    search_limit: int
    general_limit: int
    uploads_remaining: int
    searches_remaining: int
    general_remaining: int


class MetricOut(ORMBase):
    id: int
    channel_id: int
    date: str
    views: int
    estimated_minutes_watched: float
    avg_view_duration_sec: float
    avg_percentage_viewed: float
    subscribers_gained: int
    tier1_geo_share_pct: float
    studio_returning_viewers: int | None
    studio_stayed_to_watch_pct: float | None


class StudioEntryIn(BaseModel):
    channel_id: int
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    returning_viewers: int | None = Field(default=None, ge=0)
    stayed_to_watch_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class StudioUpdateIn(BaseModel):
    returning_viewers: int | None = Field(default=None, ge=0)
    stayed_to_watch_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class SyncIn(BaseModel):
    channel_id: int
    days: int = Field(default=14, ge=1, le=365)


class ChannelSummary(BaseModel):
    channel: ChannelOut
    latest_metric: MetricOut | None = None
    leads_new: int = 0
    clips_total: int = 0
    clips_scheduled: int = 0
    clips_published: int = 0
    active_campaigns: int = 0
    estimated_earnings_usd: float = 0.0


class OverviewTotals(BaseModel):
    channels_total: int = 0
    channels_connected: int = 0
    leads_total: int = 0
    leads_new: int = 0
    clips_total: int = 0
    clips_published: int = 0
    campaigns_total: int = 0
    estimated_earnings_usd: float = 0.0


class OverviewOut(BaseModel):
    channels: list[ChannelSummary]
    totals: OverviewTotals


class SyncOut(BaseModel):
    channel: ChannelOut
    synced_rows: int
    tier1_geo_share_pct: float
    latest_metric: MetricOut | None = None
