"use client";

import { useCallback, useEffect, useState } from "react";
import { Globe2, Plus, Trash2 } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  LoadingState,
  NoticeBanner,
  Num,
  PageHeader,
  Panel,
  PanelHeader,
  Select,
  Stat,
  Textarea,
  formatMoney,
  formatNumber,
} from "@/components/ui";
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
  const [geoResults, setGeoResults] = useState<Record<number, GeoCheckOut>>({});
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
      setDraft((current) =>
        current.channel_id == null ? emptyDraft(chans[0]?.id ?? null) : current
      );
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const run = async (task: () => Promise<unknown>, message: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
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
    void run(
      () =>
        apiFetch<Campaign>("/api/campaigns", {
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
        }),
      "Campaign created."
    );
    setDraft(emptyDraft(draft.channel_id));
  };

  const patch = (campaign: Campaign, data: Partial<Campaign>, message: string) =>
    run(
      () =>
        apiFetch(`/api/campaigns/${campaign.id}`, {
          method: "PATCH",
          body: JSON.stringify(data),
        }),
      message
    );

  const track = (campaign: Campaign, value: string) =>
    run(
      () =>
        apiFetch(`/api/campaigns/${campaign.id}/track`, {
          method: "POST",
          body: JSON.stringify({ tracked_views: Number(value) }),
        }),
      "Tracked views updated."
    );

  const recalculate = (campaign: Campaign) =>
    run(
      () => apiFetch(`/api/campaigns/${campaign.id}/recalculate`, { method: "POST" }),
      "Estimated earnings recalculated."
    );

  const checkGeo = async (campaign: Campaign) => {
    setError(null);
    try {
      const result = await apiFetch<GeoCheckOut>(
        `/api/campaigns/${campaign.id}/geo-eligibility?country=${encodeURIComponent(country)}`
      );
      setGeoResults((prev) => ({ ...prev, [campaign.id]: result }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const totalEarnings = campaigns.reduce((sum, item) => sum + item.estimated_earnings_usd, 0);
  const totalViews = campaigns.reduce((sum, item) => sum + item.tracked_views, 0);

  return (
    <>
      <PageHeader
        title="Campaigns"
        subtitle="Track clipping campaign CPM rates, per-clip caps, and geo eligibility."
        right={<Badge tone="neutral">{campaigns.length} campaigns</Badge>}
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <NoticeBanner message={notice} onDismiss={() => setNotice(null)} />

      {loading ? (
        <Panel>
          <LoadingState />
        </Panel>
      ) : channels.length === 0 ? (
        <Panel>
          <EmptyState title="No channels yet" description="Create a channel before tracking campaigns." />
        </Panel>
      ) : (
        <VStack gap={5}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Campaigns" value={campaigns.length} />
            <Stat label="Tracked views" value={formatNumber(totalViews)} />
            <Stat label="Est. earnings" value={formatMoney(totalEarnings)} />
            <Stat
              label="Per-clip cap (max)"
              value={formatMoney(
                campaigns.reduce((max, item) => Math.max(max, item.per_clip_cap_usd), 0)
              )}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
            <Panel>
              <PanelHeader title="New Campaign" />
              <VStack gap={4} padding={4}>
                <Field label="Channel">
                  <Select
                    value={draft.channel_id ?? ""}
                    onChange={(e) => setDraft({ ...draft, channel_id: Number(e.target.value) })}
                  >
                    {channels.map((channel) => (
                      <option key={channel.id} value={channel.id}>
                        {channel.name}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Campaign Name">
                  <Input
                    value={draft.campaign_name}
                    onChange={(e) => setDraft({ ...draft, campaign_name: e.target.value })}
                    placeholder="e.g. Creator Clipping Q4"
                  />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="CPM (USD)">
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={draft.cpm_rate_usd}
                      onChange={(e) => setDraft({ ...draft, cpm_rate_usd: e.target.value })}
                    />
                  </Field>
                  <Field label="Per-Clip Cap">
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={draft.per_clip_cap_usd}
                      onChange={(e) => setDraft({ ...draft, per_clip_cap_usd: e.target.value })}
                    />
                  </Field>
                  <Field label="Min Views">
                    <Input
                      type="number"
                      min={0}
                      value={draft.min_views_threshold}
                      onChange={(e) => setDraft({ ...draft, min_views_threshold: e.target.value })}
                    />
                  </Field>
                  <Field label="Budget Status">
                    <Select
                      value={draft.total_budget_status}
                      onChange={(e) =>
                        setDraft({ ...draft, total_budget_status: e.target.value })
                      }
                    >
                      <option value="healthy">healthy</option>
                      <option value="low">low</option>
                      <option value="ended">ended</option>
                    </Select>
                  </Field>
                </div>
                <Field label="Eligible Geos">
                  <Input
                    value={draft.eligible_geos}
                    onChange={(e) => setDraft({ ...draft, eligible_geos: e.target.value })}
                  />
                </Field>
                <Field label="Notes">
                  <Textarea
                    value={draft.notes}
                    onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
                    className="h-16"
                  />
                </Field>
                <Button
                  variant="primary"
                  label="Create campaign"
                  icon={<Plus size={14} />}
                  isDisabled={busy || !draft.campaign_name.trim()}
                  isLoading={busy}
                  onClick={create}
                />
              </VStack>
            </Panel>

            <Panel>
              <PanelHeader title="Active Campaigns" />
              {campaigns.length === 0 ? (
                <EmptyState
                  title="No campaigns yet"
                  description="Add a clipping campaign on the left to track payout caps and geo eligibility."
                />
              ) : (
                <div className="divide-y divide-hairline">
                  {campaigns.map((campaign) => {
                    const channel = channels.find((c) => c.id === campaign.channel_id);
                    const capped =
                      (campaign.tracked_views / 1000) * campaign.cpm_rate_usd >=
                      campaign.per_clip_cap_usd;
                    return (
                      <VStack key={campaign.id} gap={3} padding={4}>
                        <HStack justify="between" align="start" gap={3}>
                          <VStack gap={0} className="min-w-0">
                            <Heading level={4}>{campaign.campaign_name}</Heading>
                            <Text type="supporting" color="secondary">
                              {channel?.name ?? campaign.channel_id} · {campaign.platform_name}
                            </Text>
                          </VStack>
                          <Badge
                            tone={
                              campaign.total_budget_status === "healthy"
                                ? "ok"
                                : campaign.total_budget_status === "low"
                                  ? "warn"
                                  : "danger"
                            }
                          >
                            {campaign.total_budget_status}
                          </Badge>
                        </HStack>

                        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-element border border-hairline bg-hairline sm:grid-cols-4">
                          <Mini label="CPM" value={formatMoney(campaign.cpm_rate_usd)} />
                          <Mini label="Tracked views" value={formatNumber(campaign.tracked_views)} />
                          <Mini label="Min views" value={formatNumber(campaign.min_views_threshold)} />
                          <Mini label="Cap" value={formatMoney(campaign.per_clip_cap_usd)} />
                          <Mini
                            label="Estimated"
                            value={formatMoney(campaign.estimated_earnings_usd)}
                            highlight
                          />
                          <Mini label="Cap hit" value={capped ? "YES" : "NO"} highlight={capped} />
                          <div className="col-span-2 bg-subtle px-3 py-2">
                            <HStack gap={1} align="center">
                              <Globe2 size={12} className="text-secondary" />
                              <Text type="supporting" color="secondary">
                                Eligible geos
                              </Text>
                            </HStack>
                            <div className="mt-0.5 font-mono text-[12px] text-ink">
                              {campaign.eligible_geos}
                            </div>
                          </div>
                        </div>

                        <HStack wrap="wrap" align="center" gap={2}>
                          <form
                            className="flex items-center gap-2"
                            onSubmit={(event) => {
                              event.preventDefault();
                              const input = event.currentTarget.elements.namedItem(
                                "views"
                              ) as HTMLInputElement;
                              void track(campaign, input.value);
                            }}
                          >
                            <Input
                              name="views"
                              type="number"
                              min={0}
                              defaultValue={campaign.tracked_views}
                              aria-label={`Tracked views for ${campaign.campaign_name}`}
                              className="h-8 w-28"
                            />
                            <Button size="sm" type="submit" variant="secondary" label="Set views" isDisabled={busy} />
                          </form>
                          <Button
                            size="sm"
                            variant="secondary"
                            label="Recalculate"
                            isDisabled={busy}
                            onClick={() => void recalculate(campaign)}
                          />
                          <Button
                            size="sm"
                            variant="ghost"
                            label="Toggle budget"
                            isDisabled={busy}
                            onClick={() =>
                              void patch(
                                campaign,
                                {
                                  total_budget_status:
                                    campaign.total_budget_status === "healthy" ? "low" : "healthy",
                                },
                                "Budget status updated."
                              )
                            }
                          />
                          <IconButton
                            size="sm"
                            variant="destructive"
                            label={`Delete ${campaign.campaign_name}`}
                            tooltip={`Delete ${campaign.campaign_name}`}
                            icon={<Trash2 size={13} />}
                            isDisabled={busy}
                            onClick={() =>
                              void run(
                                () =>
                                  apiFetch(`/api/campaigns/${campaign.id}`, { method: "DELETE" }),
                                `Deleted ${campaign.campaign_name}.`
                              )
                            }
                          />
                          <HStack align="center" gap={2} className="border-l border-hairline pl-2">
                            <Input
                              value={country}
                              onChange={(e) => setCountry(e.target.value)}
                              maxLength={3}
                              aria-label="Country code"
                              className="h-8 w-16 font-mono uppercase"
                            />
                            <Button
                              size="sm"
                              variant="secondary"
                              label="Check geo"
                              onClick={() => void checkGeo(campaign)}
                            />
                            {geoResults[campaign.id] && (
                              <Badge tone={geoResults[campaign.id].eligible ? "ok" : "danger"}>
                                {geoResults[campaign.id].country}{" "}
                                {geoResults[campaign.id].eligible ? "eligible" : "ineligible"}
                              </Badge>
                            )}
                          </HStack>
                        </HStack>
                      </VStack>
                    );
                  })}
                </div>
              )}
            </Panel>
          </div>
        </VStack>
      )}
    </>
  );
}

function Mini({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div className="bg-subtle px-3 py-2">
      <Text type="supporting" color="secondary" maxLines={1}>
        {label}
      </Text>
      <div className={`mt-0.5 text-[13px] font-medium ${highlight ? "text-signal" : "text-ink"}`}>
        <Num>{value}</Num>
      </div>
    </div>
  );
}
