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

export interface Lead {
  id: number;
  channel_id: number;
  platform: string;
  source_url: string;
  source_title: string;
  creator_name: string;
  creator_subscribers: number;
  views: number;
  outlier_ratio: number;
  duration_sec: number;
  transcript_or_notes: string;
  hook_breakdown: string;
  status: "new" | "saved" | "promoted" | "dismissed";
  discovered_at: string;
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
