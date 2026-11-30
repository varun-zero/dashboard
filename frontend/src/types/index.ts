export interface Channel {
  id: number;
  name: string;
  slug: string;
  niche_category: string;
  youtube_channel_id: string | null;
  target_daily_uploads: number;
  slot_1_time: string;
  slot_2_time: string;
  timezone: string;
  gemini_rulebook: string;
  token_file_path: string | null;
  is_authenticated: boolean;
  created_at: string;
}

export interface Metric {
  id: number;
  channel_id: number;
  date: string;
  views: number;
  estimated_minutes_watched: number;
  avg_view_duration_sec: number;
  avg_percentage_viewed: number;
  subscribers_gained: number;
  tier1_geo_share_pct: number;
  studio_returning_viewers: number | null;
  studio_stayed_to_watch_pct: number | null;
}

export interface ChannelSummary {
  channel: Channel;
  latest_metric: Metric | null;
  leads_new: number;
  clips_total: number;
  clips_scheduled: number;
  clips_published: number;
  active_campaigns: number;
  estimated_earnings_usd: number;
}

export interface OverviewTotals {
  channels_total: number;
  channels_connected: number;
  leads_total: number;
  leads_new: number;
  clips_total: number;
  clips_published: number;
  campaigns_total: number;
  estimated_earnings_usd: number;
}

export interface Overview {
  channels: ChannelSummary[];
  totals: OverviewTotals;
}

export interface Quota {
  date_pt: string;
  uploads_used: number;
  searches_used: number;
  general_units_used: number;
  upload_limit: number;
  search_limit: number;
  general_limit: number;
  uploads_remaining: number;
  searches_remaining: number;
  general_remaining: number;
}

export interface HealthStatus {
  ok: boolean;
  app: string;
  client_secrets_present: boolean;
  pulsecut_available: boolean;
  rust_core_available?: boolean;
  rust_core_mode?: "pyo3" | "stdio" | "python";
}

export interface PulseCutOpenResult {
  status: "opened";
  project_path: string;
}

export type SourceMode = "hashtag" | "search" | "channel_shorts" | "url";
export type UploadWindow = "24h" | "7d" | "30d" | "90d" | "custom" | "any";
export type DurationBand = "any_short" | "sweet_spot" | "ultra_short";
export type LeadSortBy = "clip_score" | "velocity" | "outlier_ratio" | "views" | "newest";

export interface PodcastLibraryItem {
  name: string;
  handle: string;
  canonical_handle: string;
  host: string;
  category: string;
  channel_fit: string;
  tags: string[];
}

export interface HashtagPack {
  id: string;
  label: string;
  channel_fit: string;
  description: string;
  hashtags: string[];
}

export interface WatchlistPackItem {
  id: string;
  label: string;
  channel_fit: string;
  description: string;
  handles: string[];
}

export interface DiscoveryLibrary {
  podcasts: PodcastLibraryItem[];
  podcast_categories: string[];
  hashtag_packs: HashtagPack[];
  watchlist_packs: WatchlistPackItem[];
  rust_core_active: boolean;
  rust_core_mode?: "pyo3" | "stdio" | "python";
}

export interface Lead {
  id: number;
  channel_id: number;
  platform: string;
  source_url: string;
  video_id: string;
  source_title: string;
  creator_name: string;
  creator_subscribers: number;
  views: number;
  views_per_day: number;
  outlier_ratio: number;
  clip_score: number;
  clip_score_reasons: string[];
  clip_score_reasons_json?: string;
  duration_sec: number;
  upload_date: string;
  hashtags: string[];
  hashtags_json: string;
  source_mode: SourceMode | string;
  thumbnail_url: string;
  is_short: boolean;
  width: number;
  height: number;
  transcript_or_notes: string;
  hook_breakdown: string;
  status: "new" | "saved" | "promoted" | "dismissed";
  discovered_at: string;
}

export interface ScanRequestPayload {
  channel_id: number;
  source_mode: SourceMode;
  query?: string;
  hashtags?: string[];
  handles?: string[];
  url?: string;
  upload_window: UploadWindow;
  max_age_days?: number | null;
  min_views: number;
  min_ratio: number;
  duration_band: DurationBand;
  sort_by: LeadSortBy;
  shorts_only: boolean;
  locale?: string;
  english_only?: boolean;
  exclude_terms?: string[];
  max_results: number;
}

export interface ScanJob {
  scan_id: string;
  channel_id: number;
  source_mode: SourceMode;
  label: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  checked: number;
  total_candidates: number;
  matched: number;
  created: number;
  skipped: number;
  rejected_breakdown: Record<string, number>;
  message: string;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface BulkDismissPayload {
  channel_id?: number | null;
  status?: "new" | "saved" | "promoted" | "dismissed" | null;
  older_than_days?: number | null;
  non_shorts_only?: boolean;
  max_views?: number | null;
  lead_ids?: number[];
}

export interface Clip {
  id: number;
  channel_id: number;
  lead_id: number | null;
  local_file_path: string | null;
  contact_sheet_url: string | null;
  thumbnail_path: string | null;
  title: string;
  description: string;
  tags: string[];
  tags_json: string;
  category_id: string;
  privacy_status: string;
  scheduled_publish_at: string | null;
  gemini_score: number | null;
  gemini_verdict: string;
  gemini_notes: string;
  status: string;
  youtube_video_id: string | null;
  error_log: string | null;
  postmortem_status: PostmortemStatus;
  times_normal: number;
  hook_shape: string;
  engine_used: string;
  parent_clip_id: number | null;
  clip_views: number;
  clip_apv_pct: number;
  clip_shares: number;
  clip_likes: number;
  clip_duration_sec: number;
  created_at: string;
  published_at: string | null;
}

export interface LocalFile {
  file_name: string;
  size_bytes: number;
  modified_at: string;
  media_url: string;
  contact_sheet_url: string | null;
}

export interface MediaProbe {
  width: number;
  height: number;
  duration_sec: number;
  fps: number | null;
  is_short_eligible: boolean;
}

export interface Campaign {
  id: number;
  channel_id: number;
  platform_name: string;
  campaign_name: string;
  cpm_rate_usd: number;
  eligible_geos: string;
  min_views_threshold: number;
  per_clip_cap_usd: number;
  total_budget_status: "healthy" | "low" | "ended";
  tracked_views: number;
  estimated_earnings_usd: number;
  notes: string;
}

export interface CredentialStatus {
  client_secrets_present: boolean;
  client_secrets_path: string;
  client_type: string | null;
  oauth_redirect_uri: string;
  connected_channels: number;
}

export interface ActionResult {
  ok: boolean;
  message: string;
  id: number | null;
  count: number | null;
  scan_id?: string | null;
  rejected?: Record<string, number> | null;
}

export interface GeminiPacket {
  packet: string;
}

export interface GeoCheckOut {
  country: string;
  eligible: boolean;
  eligible_geos: string;
  tier1: boolean;
}

export interface SyncResult {
  channel: Channel;
  synced_rows: number;
  tier1_geo_share_pct: number;
  latest_metric: Metric | null;
}

export interface UploadResult {
  youtube_video_id: string;
  thumbnail_applied: boolean;
  probe: Record<string, unknown>;
  clip: Clip;
}

export type HookFormatType =
  | "talking_head"
  | "debate"
  | "explainer"
  | "list"
  | "story"
  | "demo";

export type ContentMapStatus =
  | "worked_for_others"
  | "in_progress"
  | "made_by_you"
  | "skip";

export type RecommendedEngine = "remotion" | "hyperframes";
export type LessonConfidence = "hunch" | "validated";
export type LessonStatus = "pending_approval" | "approved" | "rejected";
export type PostmortemStatus = "pending" | "hit" | "flop" | "neutral";

export interface HookBankEntry {
  id: number;
  channel_id: number;
  lead_id: number | null;
  clip_id: number | null;
  source_url: string;
  first_spoken_line: string;
  on_screen_hook: string;
  hook_shape: string;
  format_type: HookFormatType | string;
  duration_sec: number;
  views: number;
  outlier_ratio: number;
  is_own_hit: boolean;
  created_at: string;
}

export interface HookShapePattern {
  hook_shape: string;
  count: number;
  own_hits: number;
  avg_outlier_ratio: number;
  example_first_spoken_line: string;
  example_on_screen_hook: string;
}

export interface ContentMapEntry {
  id: number;
  channel_id: number;
  theme: string;
  topic: string;
  status: ContentMapStatus;
  outlier_count: number;
  best_hook_shape: string;
  recommended_engine: RecommendedEngine | string;
  last_clip_id: number | null;
  notes: string;
  updated_at: string;
}

export interface ContentMapThemeGroup {
  theme: string;
  topics: ContentMapEntry[];
}

export interface ChannelLesson {
  id: number;
  channel_id: number;
  lesson_text: string;
  evidence_clip_ids: number[];
  evidence_clip_ids_json: string;
  evidence_count: number;
  confidence: LessonConfidence;
  status: LessonStatus;
  created_at: string;
  approved_at: string | null;
}

export interface MemorySummary {
  channel: Channel;
  top_hook_shapes: HookShapePattern[];
  hook_bank: HookBankEntry[];
  hook_bank_total: number;
  content_map_by_theme: ContentMapThemeGroup[];
  content_map_status_counts: Record<string, number>;
  lessons_pending: ChannelLesson[];
  lessons_approved: ChannelLesson[];
  lessons_rejected_count: number;
}

export interface PostmortemBaseline {
  sample_size: number;
  building_baseline: boolean;
  median_views: number;
  median_apv_pct: number;
  median_shares_per_1k: number;
  median_likes_per_1k: number;
}

export interface PostmortemClipResult {
  clip_id: number;
  title: string;
  youtube_video_id: string | null;
  published_at: string | null;
  age_hours: number;
  views: number;
  apv_pct: number;
  shares: number;
  likes: number;
  duration_sec: number;
  hook_shape: string;
  engine_used: string;
  postmortem_status: PostmortemStatus;
  times_normal: number;
  shares_vs_normal: number;
  note: string;
  auto_logged_hook_id: number | null;
  remix_prompt: string | null;
  lesson_draft_packet: string | null;
  suggested_lesson_text: string | null;
}

export interface PostmortemRunResult {
  channel_id: number;
  channel_name: string;
  baseline: PostmortemBaseline;
  evaluated_count: number;
  hits_count: number;
  flops_count: number;
  neutrals_count: number;
  results: PostmortemClipResult[];
}

export interface PostmortemOverview {
  channel_id: number;
  channel_name: string;
  channel_slug: string;
  baseline: PostmortemBaseline;
  ready_for_review: PostmortemClipResult[];
  recent_evaluated: PostmortemClipResult[];
}

export interface ChannelActivityPoint {
  date: string;
  views: number;
  published_count: number;
}

export interface ChannelActivity {
  channel_id: number;
  days: number;
  total_views: number;
  total_published: number;
  points: ChannelActivityPoint[];
}
