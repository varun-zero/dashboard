import type { Channel } from "@/types";

export interface ChannelStarterPreset {
  packName: string;
  hashtags: string[];
  handles: string[];
  defaultExcludeTerms: string[];
  sampleQuery: string;
}

export interface WatchlistPack {
  id: string;
  label: string;
  handles: string[];
}

export const DEFAULT_EXCLUDE_TERMS: string[] = [
  "bollywood",
  "doraemon",
  "compilation",
  "reaction",
  "motivation",
  "whatsapp status",
];

export const DEFAULT_EXCLUDE_INPUT = DEFAULT_EXCLUDE_TERMS.join(", ");

export const WATCHLIST_PACKS: WatchlistPack[] = [
  {
    id: "castcutsfm",
    label: "CastCutsFM Watchlist (7)",
    handles: [
      "@Flagrant",
      "@TheoVon",
      "@ChrisWilliamson",
      "@DiaryOfACEO",
      "@LexFridman",
      "@JoeRogan",
      "@Impaulsive",
    ],
  },
  {
    id: "bytecutsfm",
    label: "ByteCutsFM Watchlist (7)",
    handles: [
      "@Fireship",
      "@MattWolfe",
      "@NetworkChuck",
      "@WesRoth",
      "@GregIsenberg",
      "@Theo",
      "@YCombinator",
    ],
  },
];

const CHANNEL_PRESETS: Record<string, ChannelStarterPreset> = {
  castcutsfm: {
    packName: "CastCutsFM Watchlist",
    hashtags: ["podcastclips", "joerogan", "theovon", "modernwisdom", "flagrant", "debateclips"],
    handles: WATCHLIST_PACKS[0].handles,
    defaultExcludeTerms: DEFAULT_EXCLUDE_TERMS,
    sampleQuery: "podcast heated debate clips",
  },
  bytecutsfm: {
    packName: "ByteCutsFM Watchlist",
    hashtags: ["aitools", "coding", "technews", "llm", "saas"],
    handles: WATCHLIST_PACKS[1].handles,
    defaultExcludeTerms: DEFAULT_EXCLUDE_TERMS,
    sampleQuery: "new ai coding tools",
  },
};

export function getChannelPreset(channel?: Pick<Channel, "slug" | "niche_category"> | null): ChannelStarterPreset {
  const slug = (channel?.slug || "").toLowerCase();
  if (slug && CHANNEL_PRESETS[slug]) {
    return CHANNEL_PRESETS[slug];
  }
  const niche = (channel?.niche_category || "").toLowerCase();
  if (niche.includes("tech") || niche.includes("ai") || niche.includes("code") || niche.includes("saas")) {
    return CHANNEL_PRESETS.bytecutsfm;
  }
  if (niche.includes("podcast") || niche.includes("stream") || niche.includes("debate")) {
    return CHANNEL_PRESETS.castcutsfm;
  }
  return {
    packName: "Starter Watchlist",
    hashtags: ["podcastclips", "aitools", "coding", "modernwisdom"],
    handles: ["@ChrisWilliamson", "@TheoVon", "@Fireship", "@MattWolfe"],
    defaultExcludeTerms: DEFAULT_EXCLUDE_TERMS,
    sampleQuery: "viral breakdown",
  };
}

export function normalizeHashtagChip(raw: string): string | null {
  const cleaned = raw.trim().replace(/^#+/, "").toLowerCase().replace(/[^a-z0-9_]/g, "").slice(0, 40);
  return cleaned.length >= 2 ? cleaned : null;
}

export function normalizeHandleChip(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) {
    const match = trimmed.match(/youtube\.com\/@([A-Za-z0-9._-]{2,64})/i);
    if (match) return `@${match[1]}`;
    return null;
  }
  const handle = trimmed.replace(/^@+/, "").replace(/\/+$/, "");
  if (!/^[A-Za-z0-9._-]{2,64}$/.test(handle)) return null;
  return `@${handle}`;
}

export function mergeChipInput(
  existing: string[],
  rawInput: string,
  kind: "hashtag" | "handle"
): string[] {
  const parts = rawInput.split(/[\s,]+/).filter(Boolean);
  const next = [...existing];
  const seen = new Set(existing.map((item) => item.toLowerCase()));
  for (const part of parts) {
    const normalized = kind === "hashtag" ? normalizeHashtagChip(part) : normalizeHandleChip(part);
    if (normalized && !seen.has(normalized.toLowerCase())) {
      seen.add(normalized.toLowerCase());
      next.push(normalized);
    }
  }
  return next;
}

export function parseCommaTerms(raw: string): string[] {
  return raw
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

export function formatCompactNumber(value: number): string {
  if (!Number.isFinite(value)) return "--";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) return `${(value / 1_000_000).toFixed(abs >= 10_000_000 ? 0 : 1)}M`;
  if (abs >= 1_000) return `${(value / 1_000).toFixed(abs >= 100_000 ? 0 : 1)}K`;
  return String(Math.round(value));
}

export function formatVelocity(viewsPerDay: number): string {
  if (!Number.isFinite(viewsPerDay) || viewsPerDay <= 0) return "--";
  return `${formatCompactNumber(viewsPerDay)}/d`;
}

export function formatRelativeAge(uploadDate: string | null | undefined, nowMs: number = Date.now()): string {
  if (!uploadDate) return "--";
  const parsed = Date.parse(uploadDate.length === 10 ? `${uploadDate}T00:00:00Z` : uploadDate);
  if (Number.isNaN(parsed)) return uploadDate;
  const diffDays = Math.max(0, Math.floor((nowMs - parsed) / 86_400_000));
  if (diffDays === 0) return "today";
  if (diffDays < 30) return `${diffDays}d ago`;
  if (diffDays < 365) return `${Math.floor(diffDays / 30)}mo ago`;
  const years = (diffDays / 365).toFixed(1).replace(/\.0$/, "");
  return `${years}y ago`;
}

export function isSafeHttpUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function formatRejectionSummary(rejected: Record<string, number> | null | undefined): string {
  if (!rejected) return "";
  const entries = Object.entries(rejected).filter(([, count]) => count > 0);
  if (entries.length === 0) return "";
  const labels: Record<string, string> = {
    non_short: "non-Short / 16:9",
    non_english: "non-English / regional",
    spam_hijack: "hashtag spam",
    too_old: "too old",
    low_views: "low views",
    duration_band: "duration band",
    excluded_term: "excluded",
    low_ratio: "low ratio",
    invalid: "invalid",
  };
  return entries.map(([key, count]) => `${count} ${labels[key] ?? key}`).join(" · ");
}

export function getClipScoreTone(score: number): "ok" | "signal" | "warn" | "neutral" {
  if (!Number.isFinite(score) || score <= 0) return "neutral";
  if (score >= 78) return "ok";
  if (score >= 60) return "signal";
  return "warn";
}

export function formatPodcastCategoryLabel(category: string): string {
  const map: Record<string, string> = {
    all: "All",
    flagship: "Flagship",
    comedy: "Comedy",
    business: "Business",
    science: "Science",
    ai_tech: "AI & Tech",
    culture: "Culture",
    sports: "Sports",
  };
  return map[category.toLowerCase()] ?? category;
}

export function filterPodcastLibrary<T extends { name: string; handle: string; host: string; category: string }>(
  podcasts: T[],
  category: string,
  query: string
): T[] {
  const normCat = (category || "all").toLowerCase();
  const needle = (query || "").trim().toLowerCase();
  return podcasts.filter((pod) => {
    if (normCat !== "all" && pod.category.toLowerCase() !== normCat) {
      return false;
    }
    if (!needle) return true;
    return (
      pod.name.toLowerCase().includes(needle) ||
      pod.handle.toLowerCase().includes(needle) ||
      pod.host.toLowerCase().includes(needle)
    );
  });
}
