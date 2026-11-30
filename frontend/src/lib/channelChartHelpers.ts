import type { ChannelActivityPoint } from "@/types";

export interface ChartActivityRow {
  date: string;
  shortDate: string;
  views: number;
  published_count: number;
}

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

/** Format ISO YYYY-MM-DD as a concise locale-independent chart tick like "Nov 30". */
export function formatShortIsoDate(isoDate: string): string {
  const parts = isoDate.slice(0, 10).split("-");
  if (parts.length !== 3) return isoDate;
  const monthIdx = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  if (monthIdx < 0 || monthIdx > 11 || Number.isNaN(day)) return isoDate;
  return `${MONTHS[monthIdx]} ${day}`;
}

/** Format large view counts concisely for Y-axis ticks (e.g. 0, 850, 1.2K, 1.5M). */
export function formatCompactViews(value: number): string {
  const safe = Math.max(0, Number(value) || 0);
  if (safe >= 1_000_000) {
    const scaled = safe / 1_000_000;
    return `${scaled >= 10 ? scaled.toFixed(0) : scaled.toFixed(1).replace(/\.0$/, "")}M`;
  }
  if (safe >= 1_000) {
    const scaled = safe / 1_000;
    return `${scaled >= 10 ? scaled.toFixed(0) : scaled.toFixed(1).replace(/\.0$/, "")}K`;
  }
  return String(Math.round(safe));
}

/** Normalize raw API points into a clean chronological 30-day chart series. */
export function buildChartActivityRows(
  points: ChannelActivityPoint[],
  days = 30,
  referenceDateIso?: string
): ChartActivityRow[] {
  if (points.length > 0) {
    return [...points]
      .sort((a, b) => a.date.localeCompare(b.date))
      .map((pt) => ({
        date: pt.date,
        shortDate: formatShortIsoDate(pt.date),
        views: Math.max(0, Math.round(Number(pt.views) || 0)),
        published_count: Math.max(0, Math.round(Number(pt.published_count) || 0)),
      }));
  }

  // Fallback empty 30-day zeroed scaffold when API hasn't returned rows yet.
  const end = referenceDateIso
    ? new Date(`${referenceDateIso.slice(0, 10)}T00:00:00Z`)
    : new Date();
  const rows: ChartActivityRow[] = [];
  for (let offset = days - 1; offset >= 0; offset -= 1) {
    const d = new Date(end.getTime() - offset * 86_400_000);
    const iso = d.toISOString().slice(0, 10);
    rows.push({
      date: iso,
      shortDate: formatShortIsoDate(iso),
      views: 0,
      published_count: 0,
    });
  }
  return rows;
}

export function summarizeChartActivity(rows: ChartActivityRow[]): {
  totalViews: number;
  totalPublished: number;
  hasAnyData: boolean;
  maxViews: number;
  maxPublished: number;
} {
  let totalViews = 0;
  let totalPublished = 0;
  let maxViews = 0;
  let maxPublished = 0;
  for (const row of rows) {
    totalViews += row.views;
    totalPublished += row.published_count;
    if (row.views > maxViews) maxViews = row.views;
    if (row.published_count > maxPublished) maxPublished = row.published_count;
  }
  return {
    totalViews,
    totalPublished,
    hasAnyData: totalViews > 0 || totalPublished > 0,
    maxViews,
    maxPublished,
  };
}
