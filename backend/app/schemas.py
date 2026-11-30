import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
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

SourceMode = Literal["hashtag", "search", "channel_shorts", "url"]
UploadWindow = Literal["24h", "7d", "30d", "90d", "custom", "any"]
DurationBand = Literal["any_short", "sweet_spot", "ultra_short"]
LeadSortBy = Literal["clip_score", "velocity", "outlier_ratio", "views", "newest"]


class LeadOut(ORMBase):
    id: int
    channel_id: int
    platform: str
    source_url: str
    video_id: str = ""
    source_title: str
    creator_name: str
    creator_subscribers: int
    views: int
    views_per_day: float = 0.0
    outlier_ratio: float
    clip_score: float = 0.0
    clip_score_reasons_json: str = "[]"
    duration_sec: int
    upload_date: str = ""
    hashtags_json: str = "[]"
    source_mode: str = "search"
    thumbnail_url: str = ""
    is_short: bool = True
    width: int = 0
    height: int = 0
    transcript_or_notes: str
    hook_breakdown: str
    status: str
    discovered_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def hashtags(self) -> list[str]:
        try:
            value = json.loads(self.hashtags_json or "[]")
            if isinstance(value, list):
                return [str(tag) for tag in value if str(tag).strip()]
        except (ValueError, TypeError):
            pass
        return []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def clip_score_reasons(self) -> list[str]:
        try:
            value = json.loads(self.clip_score_reasons_json or "[]")
            if isinstance(value, list):
                return [str(item) for item in value if str(item).strip()]
        except (ValueError, TypeError):
            pass
        return []


class LeadUpdate(BaseModel):
    source_title: str | None = None
    transcript_or_notes: str | None = None
    hook_breakdown: str | None = None
    status: str | None = Field(default=None, pattern=r"^(new|saved|promoted|dismissed)$")


class ScanRequest(BaseModel):
    channel_id: int
    source_mode: SourceMode = "channel_shorts"
    query: str | None = None
    hashtags: list[str] = Field(default_factory=list)
    handles: list[str] = Field(default_factory=list)
    url: str | None = None
    upload_window: UploadWindow = "30d"
    max_age_days: int | None = Field(default=None, ge=1, le=3650)
    min_views: int = Field(default=50000, ge=0)
    min_ratio: float = Field(default=2.0, ge=0.0)
    duration_band: DurationBand = "sweet_spot"
    sort_by: LeadSortBy = "velocity"
    shorts_only: bool = True
    locale: str = Field(default="US", min_length=2, max_length=8)
    english_only: bool = True
    exclude_terms: list[str] = Field(default_factory=list)
    max_results: int = Field(default=20, ge=1, le=50)


class ScanJobOut(BaseModel):
    scan_id: str
    channel_id: int
    source_mode: SourceMode
    label: str
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    checked: int = 0
    total_candidates: int = 0
    matched: int = 0
    created: int = 0
    skipped: int = 0
    rejected_breakdown: dict[str, int] = Field(default_factory=dict)
    message: str = ""
    error: str | None = None
    started_at: str
    finished_at: str | None = None


class BulkDismissRequest(BaseModel):
    channel_id: int | None = None
    status: str | None = Field(default=None, pattern=r"^(new|saved|promoted|dismissed)$")
    older_than_days: int | None = Field(default=None, ge=1, le=3650)
    non_shorts_only: bool = False
    max_views: int | None = Field(default=None, ge=0)
    lead_ids: list[int] | None = None


class InspectRequest(BaseModel):
    channel_id: int
    url: str = Field(min_length=8)


class ActionOut(BaseModel):
    ok: bool = True
    message: str
    id: int | None = None
    count: int | None = None
    scan_id: str | None = None
    rejected: dict[str, int] | None = None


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
    postmortem_status: str = "pending"
    times_normal: float = 0.0
    hook_shape: str = ""
    engine_used: str = ""
    parent_clip_id: int | None = None
    clip_views: int = 0
    clip_apv_pct: float = 0.0
    clip_shares: int = 0
    clip_likes: int = 0
    clip_duration_sec: float = 0.0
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
    hook_shape: str | None = Field(default=None, max_length=160)
    engine_used: str | None = Field(default=None, max_length=24)
    parent_clip_id: int | None = None
    clip_views: int | None = Field(default=None, ge=0)
    clip_apv_pct: float | None = Field(default=None, ge=0.0, le=500.0)
    clip_shares: int | None = Field(default=None, ge=0)
    clip_likes: int | None = Field(default=None, ge=0)
    clip_duration_sec: float | None = Field(default=None, ge=0.0)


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


# ----------------------------------------------------------- channel memory --

HookFormatType = Literal["talking_head", "debate", "explainer", "list", "story", "demo"]
ContentMapStatus = Literal["worked_for_others", "in_progress", "made_by_you", "skip"]
RecommendedEngine = Literal["remotion", "hyperframes"]
LessonConfidence = Literal["hunch", "validated"]
LessonStatus = Literal["pending_approval", "approved", "rejected"]
PostmortemStatus = Literal["pending", "hit", "flop", "neutral"]


class HookBankCreate(BaseModel):
    channel_id: int
    lead_id: int | None = None
    clip_id: int | None = None
    source_url: str = Field(default="", max_length=500)
    first_spoken_line: str = Field(default="")
    on_screen_hook: str = Field(default="", max_length=200)
    hook_shape: str = Field(default="", max_length=160)
    format_type: HookFormatType = "talking_head"
    duration_sec: float = Field(default=0.0, ge=0.0)
    views: int = Field(default=0, ge=0)
    outlier_ratio: float = Field(default=0.0, ge=0.0)
    is_own_hit: bool = False


class HookBankOut(ORMBase):
    id: int
    channel_id: int
    lead_id: int | None
    clip_id: int | None
    source_url: str
    first_spoken_line: str
    on_screen_hook: str
    hook_shape: str
    format_type: str
    duration_sec: float
    views: int
    outlier_ratio: float
    is_own_hit: bool
    created_at: datetime


class HookShapePatternOut(BaseModel):
    hook_shape: str
    count: int
    own_hits: int = 0
    avg_outlier_ratio: float = 0.0
    example_first_spoken_line: str = ""
    example_on_screen_hook: str = ""


class ContentMapCreate(BaseModel):
    channel_id: int
    theme: str = Field(default="General", min_length=1, max_length=80)
    topic: str = Field(min_length=1, max_length=200)
    status: ContentMapStatus = "worked_for_others"
    outlier_count: int = Field(default=1, ge=1)
    best_hook_shape: str = Field(default="", max_length=160)
    recommended_engine: RecommendedEngine = "remotion"
    last_clip_id: int | None = None
    notes: str = ""


class ContentMapUpdate(BaseModel):
    theme: str | None = Field(default=None, min_length=1, max_length=80)
    topic: str | None = Field(default=None, min_length=1, max_length=200)
    status: ContentMapStatus | None = None
    outlier_count: int | None = Field(default=None, ge=0)
    best_hook_shape: str | None = Field(default=None, max_length=160)
    recommended_engine: RecommendedEngine | None = None
    last_clip_id: int | None = None
    notes: str | None = None


class ContentMapOut(ORMBase):
    id: int
    channel_id: int
    theme: str
    topic: str
    status: str
    outlier_count: int
    best_hook_shape: str
    recommended_engine: str
    last_clip_id: int | None
    notes: str
    updated_at: datetime


class ContentMapThemeGroupOut(BaseModel):
    theme: str
    topics: list[ContentMapOut]


class ChannelLessonCreate(BaseModel):
    channel_id: int
    lesson_text: str = Field(min_length=6)
    evidence_clip_ids: list[int] = Field(default_factory=list)


class ChannelLessonOut(ORMBase):
    id: int
    channel_id: int
    lesson_text: str
    evidence_clip_ids_json: str = "[]"
    evidence_count: int
    confidence: str
    status: str
    created_at: datetime
    approved_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def evidence_clip_ids(self) -> list[int]:
        try:
            loaded = json.loads(self.evidence_clip_ids_json or "[]")
            if isinstance(loaded, list):
                return [int(x) for x in loaded]
        except (ValueError, TypeError):
            pass
        return []


class MemorySummaryOut(BaseModel):
    channel: ChannelOut
    top_hook_shapes: list[HookShapePatternOut]
    hook_bank: list[HookBankOut]
    hook_bank_total: int
    content_map_by_theme: list[ContentMapThemeGroupOut]
    content_map_status_counts: dict[str, int]
    lessons_pending: list[ChannelLessonOut]
    lessons_approved: list[ChannelLessonOut]
    lessons_rejected_count: int = 0


# ----------------------------------------------------------- day-3 postmortem --

class PostmortemBaselineOut(BaseModel):
    sample_size: int
    building_baseline: bool
    median_views: float
    median_apv_pct: float
    median_shares_per_1k: float
    median_likes_per_1k: float


class PostmortemClipResultOut(BaseModel):
    clip_id: int
    title: str
    youtube_video_id: str | None = None
    published_at: datetime | None = None
    age_hours: float = 0.0
    views: int = 0
    apv_pct: float = 0.0
    shares: int = 0
    likes: int = 0
    duration_sec: float = 0.0
    hook_shape: str = ""
    engine_used: str = ""
    postmortem_status: PostmortemStatus
    times_normal: float = 0.0
    shares_vs_normal: float = 0.0
    note: str = ""
    auto_logged_hook_id: int | None = None
    remix_prompt: str | None = None
    lesson_draft_packet: str | None = None
    suggested_lesson_text: str | None = None


class PostmortemRunIn(BaseModel):
    force_clip_id: int | None = None


class PostmortemRunOut(BaseModel):
    channel_id: int
    channel_name: str
    baseline: PostmortemBaselineOut
    evaluated_count: int
    hits_count: int
    flops_count: int
    neutrals_count: int
    results: list[PostmortemClipResultOut]


class PostmortemOverviewOut(BaseModel):
    channel_id: int
    channel_name: str
    channel_slug: str
    baseline: PostmortemBaselineOut
    ready_for_review: list[PostmortemClipResultOut]
    recent_evaluated: list[PostmortemClipResultOut]


class ChannelActivityPointOut(BaseModel):
    date: str  # YYYY-MM-DD
    views: int = 0
    published_count: int = 0


class ChannelActivityOut(BaseModel):
    channel_id: int
    days: int
    total_views: int = 0
    total_published: int = 0
    points: list[ChannelActivityPointOut]
