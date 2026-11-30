"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Divider } from "@astryxdesign/core/Divider";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import type { ChannelSummary } from "@/types";
import ChannelActivityChart from "./ChannelActivityChart";
import { Badge, ErrorBanner, Field, Input, Num, formatNumber } from "./ui";

export default function ChannelCard({
  summary,
  onChanged,
}: {
  summary: ChannelSummary;
  onChanged: () => void;
}) {
  const { channel, latest_metric } = summary;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [chartRefreshKey, setChartRefreshKey] = useState(0);
  const [returning, setReturning] = useState(
    latest_metric?.studio_returning_viewers != null
      ? String(latest_metric.studio_returning_viewers)
      : ""
  );
  const [stayed, setStayed] = useState(
    latest_metric?.studio_stayed_to_watch_pct != null
      ? String(latest_metric.studio_stayed_to_watch_pct)
      : ""
  );

  useEffect(() => {
    setReturning(
      latest_metric?.studio_returning_viewers != null
        ? String(latest_metric.studio_returning_viewers)
        : ""
    );
    setStayed(
      latest_metric?.studio_stayed_to_watch_pct != null
        ? String(latest_metric.studio_stayed_to_watch_pct)
        : ""
    );
  }, [
    latest_metric?.id,
    latest_metric?.studio_returning_viewers,
    latest_metric?.studio_stayed_to_watch_pct,
  ]);

  const run = async (task: () => Promise<unknown>, opts?: { refreshChart?: boolean }) => {
    setBusy(true);
    setError(null);
    try {
      await task();
      if (opts?.refreshChart) {
        setChartRefreshKey((k) => k + 1);
      }
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card padding={4} elevation="none" className="border border-hairline">
      <VStack gap={4}>
        <ErrorBanner message={error} onDismiss={() => setError(null)} />

        <HStack justify="between" align="start" gap={3}>
          <VStack gap={1} className="min-w-0">
            <HStack gap={2} align="center" wrap="wrap">
              <Heading level={4}>{channel.name}</Heading>
              <Badge tone={channel.is_authenticated ? "ok" : "danger"}>
                {channel.is_authenticated ? "Connected" : "Not linked"}
              </Badge>
            </HStack>
            <Text type="supporting" color="secondary">
              {channel.niche_category} · {channel.slug}
            </Text>
          </VStack>
          <Text type="supporting" color="secondary" hasTabularNumbers>
            {summary.clips_published} published · {summary.clips_scheduled} scheduled
          </Text>
        </HStack>

        <Divider />

        <HStack justify="between" align="center" wrap="wrap" gap={2}>
          <Text type="supporting" color="secondary" hasTabularNumbers>
            {channel.slot_1_time}
            {channel.target_daily_uploads === 2 ? ` · ${channel.slot_2_time}` : ""} ·{" "}
            {channel.timezone}
          </Text>
          <SegmentedControl
            label={`Daily upload ramp for ${channel.name}`}
            size="sm"
            value={String(channel.target_daily_uploads)}
            isDisabled={busy}
            onChange={(nextValue) => {
              const target = Number(nextValue);
              if (target === channel.target_daily_uploads) return;
              void run(() =>
                apiFetch(`/api/channels/${channel.id}`, {
                  method: "PATCH",
                  body: JSON.stringify({ target_daily_uploads: target }),
                })
              );
            }}
          >
            <SegmentedControlItem value="1" label="1/day" />
            <SegmentedControlItem value="2" label="2/day" />
          </SegmentedControl>
        </HStack>

        <div className="grid grid-cols-3 gap-px overflow-hidden rounded-element border border-hairline bg-hairline">
          <MetricCell label="Views" value={latest_metric ? formatNumber(latest_metric.views) : "--"} />
          <MetricCell
            label="Avg viewed"
            value={latest_metric ? `${latest_metric.avg_percentage_viewed.toFixed(1)}%` : "--"}
          />
          <MetricCell
            label="Tier-1 geo"
            value={latest_metric ? `${latest_metric.tier1_geo_share_pct.toFixed(1)}%` : "--"}
          />
          <MetricCell
            label="Subs gained"
            value={latest_metric ? formatNumber(latest_metric.subscribers_gained) : "--"}
          />
          <MetricCell
            label="Returning"
            value={
              latest_metric?.studio_returning_viewers != null
                ? formatNumber(latest_metric.studio_returning_viewers)
                : "--"
            }
          />
          <MetricCell
            label="Stayed"
            value={
              latest_metric?.studio_stayed_to_watch_pct != null
                ? `${latest_metric.studio_stayed_to_watch_pct.toFixed(1)}%`
                : "--"
            }
          />
        </div>

        <ChannelActivityChart
          channelId={channel.id}
          channelName={channel.name}
          refreshKey={chartRefreshKey}
        />

        <HStack align="end" gap={2}>
          <div className="min-w-0 flex-1">
            <Field label="Returning">
              <Input
                type="number"
                min={0}
                value={returning}
                onChange={(e) => setReturning(e.target.value)}
                placeholder="—"
              />
            </Field>
          </div>
          <div className="min-w-0 flex-1">
            <Field label="Stayed %">
              <Input
                type="number"
                min={0}
                max={100}
                step="0.1"
                value={stayed}
                onChange={(e) => setStayed(e.target.value)}
                placeholder="—"
              />
            </Field>
          </div>
          <IconButton
            size="md"
            variant="secondary"
            label={`Save Studio metrics for ${channel.name}`}
            tooltip="Save Studio metrics"
            isDisabled={busy}
            icon={<Save size={14} />}
            onClick={() =>
              void run(
                () =>
                  apiFetch("/api/analytics/studio-entry", {
                    method: "POST",
                    body: JSON.stringify({
                      channel_id: channel.id,
                      date: latest_metric?.date ?? new Date().toISOString().slice(0, 10),
                      returning_viewers: returning === "" ? null : Number(returning),
                      stayed_to_watch_pct: stayed === "" ? null : Number(stayed),
                    }),
                  }),
                { refreshChart: true }
              )
            }
          />
          <Button
            size="md"
            variant="secondary"
            label="Sync"
            isDisabled={busy || !channel.is_authenticated}
            isLoading={busy}
            icon={<RefreshCw size={14} />}
            onClick={() =>
              void run(
                () =>
                  apiFetch("/api/analytics/sync", {
                    method: "POST",
                    body: JSON.stringify({ channel_id: channel.id, days: 30 }),
                  }),
                { refreshChart: true }
              )
            }
          />
        </HStack>
      </VStack>
    </Card>
  );
}

function MetricCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-subtle px-3 py-2.5">
      <Text type="supporting" color="secondary" maxLines={1}>
        {label}
      </Text>
      <div className="mt-0.5 text-[14px] font-medium text-ink">
        <Num>{value}</Num>
      </div>
    </div>
  );
}
