"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { ChannelSummary, Metric } from "@/types";
import { Badge, Button, ErrorBanner, Input, Num, formatNumber } from "./ui";

function Sparkline({ channelId }: { channelId: number }) {
  const [points, setPoints] = useState<number[]>([]);
  useEffect(() => {
    let mounted = true;
    apiFetch<Metric[]>(`/api/analytics/metrics?channel_id=${channelId}&days=14`)
      .then((rows) => {
        if (mounted) setPoints(rows.slice(0, 14).reverse().map((row) => row.views));
      })
      .catch(() => undefined);
    return () => {
      mounted = false;
    };
  }, [channelId]);

  const values = points.length ? points : [0, 0];
  const max = Math.max(...values, 1);
  const coords = values
    .map((v, i) => `${(i / Math.max(values.length - 1, 1)) * 100},${24 - (v / max) * 20}`)
    .join(" ");

  return (
    <svg viewBox="0 0 100 24" preserveAspectRatio="none" className="h-6 w-24" aria-hidden="true">
      <polyline
        points={coords}
        fill="none"
        stroke={points.length ? "#34D399" : "#3A414E"}
        strokeWidth="1.5"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

export default function ChannelCard({ summary, onChanged }: { summary: ChannelSummary; onChanged: () => void }) {
  const { channel, latest_metric } = summary;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [returning, setReturning] = useState(
    latest_metric?.studio_returning_viewers != null ? String(latest_metric.studio_returning_viewers) : ""
  );
  const [stayed, setStayed] = useState(
    latest_metric?.studio_stayed_to_watch_pct != null ? String(latest_metric.studio_stayed_to_watch_pct) : ""
  );

  const run = async (task: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await task();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="rounded-card border border-hairline bg-surface p-4 shadow-card">
      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="truncate text-[14px] font-semibold tracking-[-0.02em] text-ink">{channel.name}</h3>
            <Badge tone={channel.is_authenticated ? "ok" : "danger"}>
              {channel.is_authenticated ? "Connected" : "Not linked"}
            </Badge>
          </div>
          <div className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.06em] text-secondary">
            {channel.niche_category} <span className="text-quiet">·</span> {channel.slug}
          </div>
        </div>
        <Sparkline channelId={channel.id} />
      </div>

      <div className="mt-4 flex items-center justify-between border-y border-hairline py-2.5">
        <span className="font-mono text-[11px] tabular-nums text-secondary">
          {channel.slot_1_time}
          {channel.target_daily_uploads === 2 ? ` · ${channel.slot_2_time}` : ""}
          <span className="ml-1 text-quiet">{channel.timezone}</span>
        </span>
        <div className="flex overflow-hidden rounded-[7px] border border-hairline">
          {[1, 2].map((value) => (
            <button
              key={value}
              disabled={busy}
              onClick={() => run(() => apiFetch(`/api/channels/${channel.id}`, {
                method: "PATCH",
                body: JSON.stringify({ target_daily_uploads: value }),
              }))}
              className={`h-7 px-2.5 font-mono text-[10px] tabular-nums transition-colors disabled:opacity-50 ${
                channel.target_daily_uploads === value
                  ? "bg-signal text-white"
                  : "bg-surface text-secondary hover:bg-hover"
              }`}
            >
              {value}/DAY
            </button>
          ))}
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2">
        <Cell label="Views" value={latest_metric ? formatNumber(latest_metric.views) : "--"} />
        <Cell label="Avg viewed" value={latest_metric ? `${latest_metric.avg_percentage_viewed.toFixed(1)}%` : "--"} />
        <Cell label="Tier-1 geo" value={latest_metric ? `${latest_metric.tier1_geo_share_pct.toFixed(1)}%` : "--"} />
        <Cell label="Subs gained" value={latest_metric ? formatNumber(latest_metric.subscribers_gained) : "--"} />
        <Cell label="Returning" value={latest_metric?.studio_returning_viewers != null ? formatNumber(latest_metric.studio_returning_viewers) : "--"} />
        <Cell label="Stayed" value={latest_metric?.studio_stayed_to_watch_pct != null ? `${latest_metric.studio_stayed_to_watch_pct.toFixed(1)}%` : "--"} />
      </div>

      <div className="mt-3 flex items-end gap-2">
        <label className="min-w-0 flex-1">
          <span className="mb-1 block text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Returning</span>
          <Input type="number" min={0} value={returning} onChange={(e) => setReturning(e.target.value)} placeholder="—" />
        </label>
        <label className="min-w-0 flex-1">
          <span className="mb-1 block text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Stayed %</span>
          <Input type="number" min={0} max={100} step="0.1" value={stayed} onChange={(e) => setStayed(e.target.value)} placeholder="—" />
        </label>
        <Button size="sm" disabled={busy} onClick={() => run(() => apiFetch("/api/analytics/studio-entry", {
          method: "POST",
          body: JSON.stringify({
            channel_id: channel.id,
            date: latest_metric?.date ?? new Date().toISOString().slice(0, 10),
            returning_viewers: returning === "" ? null : Number(returning),
            stayed_to_watch_pct: stayed === "" ? null : Number(stayed),
          }),
        }))} title="Save Studio values">
          <Save size={13} />
        </Button>
        <Button size="sm" disabled={busy || !channel.is_authenticated} onClick={() => run(() => apiFetch("/api/analytics/sync", {
          method: "POST",
          body: JSON.stringify({ channel_id: channel.id, days: 14 }),
        }))}>
          <RefreshCw size={13} className={busy ? "animate-spin" : ""} /> Sync
        </Button>
      </div>
    </article>
  );
}

function Cell({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[8px] border border-hairline bg-subtle px-2.5 py-2">
      <div className="truncate text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{label}</div>
      <div className="mt-1 font-mono text-[14px] tabular-nums text-ink"><Num>{value}</Num></div>
    </div>
  );
}
