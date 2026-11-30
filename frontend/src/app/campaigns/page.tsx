"use client";

import { useCallback, useEffect, useState } from "react";
import { Globe2, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, EmptyState, ErrorBanner, Field, Input, LoadingState, Num, PageHeader, Panel, PanelHeader, Select, Stat, Textarea, formatMoney, formatNumber } from "@/components/ui";
import type { Campaign, Channel, GeoCheckOut } from "@/types";

type Draft = {
  channel_id: number | null;
  platform_name: string;
  campaign_name: string;
  cpm_rate_usd: string;
  eligible_geos: string;
  min_views_threshold: string;
  per_clip_cap_usd: string;
  total_budget_status: string;
  notes: string;
};

const emptyDraft = (channelId: number | null): Draft => ({
  channel_id: channelId,
  platform_name: "YouTube Shorts",
  campaign_name: "",
  cpm_rate_usd: "1.00",
  eligible_geos: "US, UK, CA, AU",
  min_views_threshold: "1000",
  per_clip_cap_usd: "100.00",
  total_budget_status: "healthy",
  notes: "",
});

export default function CampaignsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [draft, setDraft] = useState<Draft>(emptyDraft(null));
  const [country, setCountry] = useState("US");
  const [geoResult, setGeoResult] = useState<GeoCheckOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [chans, list] = await Promise.all([
        apiFetch<Channel[]>("/api/channels"),
        apiFetch<Campaign[]>("/api/campaigns"),
      ]);
      setChannels(chans);
      setCampaigns(list);
      setDraft((current) => current.channel_id == null ? emptyDraft(chans[0]?.id ?? null) : current);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const run = async (task: () => Promise<unknown>, message: string) => {
    setBusy(true); setError(null); setNotice(null);
    try {
      await task();
      setNotice(message);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const create = () => {
    if (!draft.channel_id || !draft.campaign_name.trim()) return;
    void run(() => apiFetch<Campaign>("/api/campaigns", {
      method: "POST",
      body: JSON.stringify({
        channel_id: draft.channel_id,
        platform_name: draft.platform_name,
        campaign_name: draft.campaign_name,
        cpm_rate_usd: Number(draft.cpm_rate_usd),
        eligible_geos: draft.eligible_geos,
        min_views_threshold: Number(draft.min_views_threshold),
        per_clip_cap_usd: Number(draft.per_clip_cap_usd),
        total_budget_status: draft.total_budget_status,
        notes: draft.notes,
      }),
    }), "Created");
    setDraft(emptyDraft(draft.channel_id));
  };

  const patch = (campaign: Campaign, data: Partial<Campaign>, message: string) =>
    run(() => apiFetch(`/api/campaigns/${campaign.id}`, { method: "PATCH", body: JSON.stringify(data) }), message);

  const track = (campaign: Campaign, value: string) =>
    run(() => apiFetch(`/api/campaigns/${campaign.id}/track`, {
      method: "POST", body: JSON.stringify({ tracked_views: Number(value) }),
    }), "Updated");

  const recalculate = (campaign: Campaign) =>
    run(() => apiFetch(`/api/campaigns/${campaign.id}/recalculate`, { method: "POST" }), "Recalculated");

  const checkGeo = async (campaign: Campaign) => {
    setError(null);
    try {
      setGeoResult(await apiFetch<GeoCheckOut>(`/api/campaigns/${campaign.id}/geo-eligibility?country=${encodeURIComponent(country)}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const totalEarnings = campaigns.reduce((sum, item) => sum + item.estimated_earnings_usd, 0);
  const totalViews = campaigns.reduce((sum, item) => sum + item.tracked_views, 0);

  return (
    <>
      <PageHeader title="Campaigns" right={<Badge tone="neutral">{campaigns.length} campaigns</Badge>} />
      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      {notice && <div className="mb-4 rounded-[8px] border border-ok-border bg-ok-bg px-3 py-2 font-mono text-[11px] text-ok">{notice}</div>}

      {loading ? (
        <Panel><LoadingState /></Panel>
      ) : channels.length === 0 ? (
        <Panel><EmptyState>No channels yet</EmptyState></Panel>
      ) : (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Campaigns" value={campaigns.length} />
            <Stat label="Tracked Views" value={formatNumber(totalViews)} />
            <Stat label="Est. Earnings" value={formatMoney(totalEarnings)} />
            <Stat label="Per-Clip Cap (Max)" value={formatMoney(campaigns.reduce((max, item) => Math.max(max, item.per_clip_cap_usd), 0))} />
          </div>

          <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
            <Panel>
              <PanelHeader title="New Campaign" />
              <div className="space-y-4 p-4">
                <Field label="Channel">
                  <Select value={draft.channel_id ?? ""} onChange={(e) => setDraft({ ...draft, channel_id: Number(e.target.value) })}>
                    {channels.map((channel) => <option key={channel.id} value={channel.id}>{channel.name}</option>)}
                  </Select>
                </Field>
                <Field label="Campaign Name"><Input value={draft.campaign_name} onChange={(e) => setDraft({ ...draft, campaign_name: e.target.value })} /></Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="CPM (USD)"><Input type="number" min={0} step="0.01" value={draft.cpm_rate_usd} onChange={(e) => setDraft({ ...draft, cpm_rate_usd: e.target.value })} /></Field>
                  <Field label="Per-Clip Cap"><Input type="number" min={0} step="0.01" value={draft.per_clip_cap_usd} onChange={(e) => setDraft({ ...draft, per_clip_cap_usd: e.target.value })} /></Field>
                  <Field label="Min Views"><Input type="number" min={0} value={draft.min_views_threshold} onChange={(e) => setDraft({ ...draft, min_views_threshold: e.target.value })} /></Field>
                  <Field label="Budget Status">
                    <Select value={draft.total_budget_status} onChange={(e) => setDraft({ ...draft, total_budget_status: e.target.value })}>
                      <option value="healthy">healthy</option><option value="low">low</option><option value="ended">ended</option>
                    </Select>
                  </Field>
                </div>
                <Field label="Eligible Geos"><Input value={draft.eligible_geos} onChange={(e) => setDraft({ ...draft, eligible_geos: e.target.value })} /></Field>
                <Field label="Notes"><Textarea value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} className="h-14" /></Field>
                <Button variant="primary" onClick={create} disabled={busy || !draft.campaign_name.trim()}><Plus size={14} /> Create campaign</Button>
              </div>
            </Panel>

            <Panel>
              <PanelHeader title="Active Campaigns" />
              {campaigns.length === 0 ? (
                <EmptyState>No campaigns yet</EmptyState>
              ) : (
                <div className="divide-y divide-hairline">
                  {campaigns.map((campaign) => {
                    const channel = channels.find((c) => c.id === campaign.channel_id);
                    const capped = campaign.tracked_views / 1000 * campaign.cpm_rate_usd >= campaign.per_clip_cap_usd;
                    return (
                      <div key={campaign.id} className="p-4">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-semibold text-ink">{campaign.campaign_name}</div>
                            <div className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-quiet">
                              {channel?.name ?? campaign.channel_id} <span className="text-hairline">·</span> {campaign.platform_name}
                            </div>
                          </div>
                          <Badge tone={campaign.total_budget_status === "healthy" ? "ok" : campaign.total_budget_status === "low" ? "warn" : "danger"}>{campaign.total_budget_status}</Badge>
                        </div>
                        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                          <Mini label="CPM" value={formatMoney(campaign.cpm_rate_usd)} />
                          <Mini label="Tracked Views" value={formatNumber(campaign.tracked_views)} />
                          <Mini label="Min Views" value={formatNumber(campaign.min_views_threshold)} />
                          <Mini label="Cap" value={formatMoney(campaign.per_clip_cap_usd)} />
                          <Mini label="Estimated" value={formatMoney(campaign.estimated_earnings_usd)} signal />
                          <Mini label="Cap Hit" value={capped ? "YES" : "NO"} signal={capped} />
                          <div className="col-span-2 rounded-[8px] border border-hairline bg-subtle px-3 py-2">
                            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary"><Globe2 size={12} /> Geos</div>
                            <div className="mt-1 font-mono text-[11px] text-ink">{campaign.eligible_geos}</div>
                          </div>
                        </div>
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <form className="flex gap-2" onSubmit={(event) => {
                            event.preventDefault();
                            const input = event.currentTarget.elements.namedItem("views") as HTMLInputElement;
                            track(campaign, input.value);
                          }}>
                            <Input name="views" type="number" min={0} defaultValue={campaign.tracked_views} className="w-28" />
                            <Button size="sm" type="submit" disabled={busy}>Set Views</Button>
                          </form>
                          <Button size="sm" onClick={() => recalculate(campaign)} disabled={busy}>Recalculate</Button>
                          <Button size="sm" variant="danger" onClick={() => run(() => apiFetch(`/api/campaigns/${campaign.id}`, { method: "DELETE" }), "Deleted")} disabled={busy}><Trash2 size={13} /></Button>
                          <div className="flex items-center gap-2 border-l border-hairline pl-2">
                            <Input value={country} onChange={(e) => setCountry(e.target.value)} maxLength={3} className="w-16" />
                            <Button size="sm" onClick={() => checkGeo(campaign)}>Check geo</Button>
                            {geoResult && <span className={`font-mono text-[10px] ${geoResult.eligible ? "text-ok" : "text-danger"}`}>{geoResult.country} {geoResult.eligible ? "ELIGIBLE" : "NOT ELIGIBLE"}</span>}
                          </div>
                        </div>
                        <button
                          className="mt-2 text-[11px] font-medium text-signal hover:underline"
                          onClick={() => patch(campaign, { total_budget_status: campaign.total_budget_status === "healthy" ? "low" : "healthy" }, "Updated")}
                        >
                          Toggle budget status
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}
    </>
  );
}

function Mini({ label, value, signal }: { label: string; value: string; signal?: boolean }) {
  return (
    <div className="rounded-[8px] border border-hairline bg-subtle px-3 py-2">
      <div className="truncate text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{label}</div>
      <div className={`mt-1 font-mono text-[13px] tabular-nums ${signal ? "text-signal" : "text-ink"}`}><Num>{value}</Num></div>
    </div>
  );
}
