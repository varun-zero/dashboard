"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Plus } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Link } from "@astryxdesign/core/Link";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import ChannelCard from "@/components/ChannelCard";
import PostmortemPanel from "@/components/PostmortemPanel";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  Panel,
  PanelHeader,
  Stat,
  formatMoney,
} from "@/components/ui";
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

  useEffect(() => {
    void load();
  }, [load]);

  const totals = overview?.totals;

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Multi-channel YouTube Shorts throughput, quota, and health."
        right={
          <Button
            variant="primary"
            href="/channels"
            icon={<Plus size={15} />}
            label="Add channel"
          />
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />

      {loading ? (
        <Panel>
          <LoadingState />
        </Panel>
      ) : (
        <VStack gap={6}>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            <Stat label="Channels" value={totals?.channels_total ?? "--"} />
            <Stat label="Connected" value={totals?.channels_connected ?? "--"} />
            <Stat label="New leads" value={totals?.leads_new ?? "--"} />
            <Stat label="Queue items" value={totals?.clips_total ?? "--"} />
            <Stat label="Published" value={totals?.clips_published ?? "--"} />
            <Stat
              label="Est. earnings"
              value={totals ? formatMoney(totals.estimated_earnings_usd) : "--"}
            />
          </div>

          <Panel>
            <PanelHeader
              title="Daily API Quota"
              right={
                <Text type="supporting" color="secondary">
                  Resets 00:00 PT
                </Text>
              }
            />
            <div className="grid divide-y divide-hairline sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              <QuotaCell
                label="Uploads"
                used={quota?.uploads_used ?? null}
                limit={quota?.upload_limit ?? null}
              />
              <QuotaCell
                label="Searches"
                used={quota?.searches_used ?? null}
                limit={quota?.search_limit ?? null}
              />
              <QuotaCell
                label="General units"
                used={quota?.general_units_used ?? null}
                limit={quota?.general_limit ?? null}
              />
            </div>
          </Panel>

          <VStack gap={3}>
            <HStack justify="between" align="center">
              <Heading level={3}>Channel Health</Heading>
              <Link href="/channels" type="supporting">
                <HStack gap={1} align="center">
                  <span>Manage channels</span>
                  <ArrowUpRight size={13} />
                </HStack>
              </Link>
            </HStack>

            {overview && overview.channels.length > 0 ? (
              <div className="grid gap-4 lg:grid-cols-2">
                {overview.channels.map((item) => (
                  <ChannelCard key={item.channel.id} summary={item} onChanged={load} />
                ))}
              </div>
            ) : (
              <Panel>
                <EmptyState
                  title="No channels yet"
                  description="Add your first CutsFM Brand Account channel to start tracking health and scheduling uploads."
                  actions={
                    <Button
                      variant="primary"
                      size="sm"
                      href="/channels"
                      icon={<Plus size={14} />}
                      label="Add channel"
                    />
                  }
                />
              </Panel>
            )}
          </VStack>

          {overview && overview.channels.length > 0 && (
            <PostmortemPanel channels={overview.channels.map((item) => item.channel)} />
          )}
        </VStack>
      )}
    </>
  );
}

function QuotaCell({
  label,
  used,
  limit,
}: {
  label: string;
  used: number | null;
  limit: number | null;
}) {
  const safeMax = limit && limit > 0 ? limit : 1;
  const safeVal = used != null ? Math.min(safeMax, Math.max(0, used)) : 0;
  const variant =
    used != null && limit != null && limit > 0 && used / limit >= 0.85 ? "warning" : "accent";

  return (
    <VStack gap={2} padding={4}>
      <HStack justify="between" align="end">
        <Text type="supporting" color="secondary">
          {label}
        </Text>
        <Text type="label" hasTabularNumbers>
          {used ?? "--"}
          <span className="text-secondary">/{limit ?? "--"}</span>
        </Text>
      </HStack>
      <ProgressBar
        label={`${label} quota usage`}
        isLabelHidden
        value={safeVal}
        max={safeMax}
        variant={variant}
      />
    </VStack>
  );
}
