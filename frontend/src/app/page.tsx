"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import ChannelCard from "@/components/ChannelCard";
import { Badge, Button, EmptyState, ErrorBanner, LoadingState, PageHeader, Panel, PanelHeader, Stat, formatMoney } from "@/components/ui";
import type { Overview, Quota } from "@/types";

export default function OverviewPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [data, q] = await Promise.all([
        apiFetch<Overview>("/api/analytics/summary"),
        apiFetch<Quota>("/api/analytics/quota"),
      ]);
      setOverview(data);
      setQuota(q);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const totals = overview?.totals;

  return (
    <>
      <PageHeader
        title="Overview"
        right={<Link href="/channels"><Button variant="primary"><Plus size={14} /> Add channel</Button></Link>}
      />
      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      {loading ? (
        <Panel><LoadingState /></Panel>
      ) : (
        <div className="space-y-6">
          <Panel>
            <PanelHeader
              title="Daily API Quota"
              right={<span className="font-mono text-[10px] uppercase tracking-[0.06em] text-quiet">Resets 00:00 PT</span>}
            />
            <div className="grid gap-3 p-4 sm:grid-cols-3">
              <QuotaCell label="Uploads" used={quota?.uploads_used ?? null} limit={quota?.upload_limit ?? null} />
              <QuotaCell label="Searches" used={quota?.searches_used ?? null} limit={quota?.search_limit ?? null} />
              <QuotaCell label="General Units" used={quota?.general_units_used ?? null} limit={quota?.general_limit ?? null} />
            </div>
          </Panel>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            <Stat label="Channels" value={totals?.channels_total ?? "--"} />
            <Stat label="Connected" value={totals?.channels_connected ?? "--"} />
            <Stat label="New Leads" value={totals?.leads_new ?? "--"} />
            <Stat label="Queue Items" value={totals?.clips_total ?? "--"} />
            <Stat label="Published" value={totals?.clips_published ?? "--"} />
            <Stat label="Est. Earnings" value={totals ? formatMoney(totals.estimated_earnings_usd) : "--"} />
          </div>

          <Panel>
            <PanelHeader
              title="Channel Health"
              right={<Link href="/channels" className="inline-flex items-center gap-1 text-[11px] font-medium text-signal hover:underline">Manage channels <ArrowUpRight size={12} /></Link>}
            />
            {overview && overview.channels.length > 0 ? (
              <div className="grid gap-4 p-4 lg:grid-cols-2">
                {overview.channels.map((item) => <ChannelCard key={item.channel.id} summary={item} onChanged={load} />)}
              </div>
            ) : (
              <EmptyState>No channels yet</EmptyState>
            )}
          </Panel>
        </div>
      )}
    </>
  );
}

function QuotaCell({ label, used, limit }: { label: string; used: number | null; limit: number | null }) {
  const pct = used != null && limit != null && limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
  return (
    <div className="rounded-[8px] border border-hairline bg-subtle px-3.5 py-3">
      <div className="flex items-baseline justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{label}</span>
        <span className="font-mono text-[13px] tabular-nums text-ink">
          {used ?? "--"}<span className="text-quiet">/{limit ?? "--"}</span>
        </span>
      </div>
      <div className="mt-2.5 h-1 overflow-hidden rounded-[4px] bg-hairline">
        <div className="h-full bg-signal transition-all" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
