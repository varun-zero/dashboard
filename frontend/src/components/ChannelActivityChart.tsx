"use client";

import { memo, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { HStack } from "@astryxdesign/core/HStack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { useThemeMode } from "@/components/AstryxProviders";
import { Num, formatNumber } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import {
  buildChartActivityRows,
  formatCompactViews,
  summarizeChartActivity,
  type ChartActivityRow,
} from "@/lib/channelChartHelpers";
import type { ChannelActivity } from "@/types";

interface TooltipPayloadItem {
  dataKey?: string;
  value?: number;
  payload?: ChartActivityRow;
}

function ActivityTooltip({
  active,
  payload,
  viewsColor,
  pubsColor,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  viewsColor: string;
  pubsColor: string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  const row = payload[0]?.payload;
  if (!row) return null;

  return (
    <div className="rounded-element border border-hairline bg-surface px-3 py-2 shadow-lg">
      <Text type="supporting" weight="semibold" className="mb-1 block">
        {row.shortDate}{" "}
        <span className="font-normal text-secondary">({row.date})</span>
      </Text>
      <VStack gap={1}>
        <HStack justify="between" align="center" gap={4}>
          <HStack gap={1.5} align="center">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: viewsColor }}
            />
            <Text type="supporting" color="secondary">
              Views
            </Text>
          </HStack>
          <Text type="supporting" weight="semibold" hasTabularNumbers>
            {formatNumber(row.views)}
          </Text>
        </HStack>
        <HStack justify="between" align="center" gap={4}>
          <HStack gap={1.5} align="center">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: pubsColor }}
            />
            <Text type="supporting" color="secondary">
              Published
            </Text>
          </HStack>
          <Text type="supporting" weight="semibold" hasTabularNumbers>
            {row.published_count}
          </Text>
        </HStack>
      </VStack>
    </div>
  );
}

function ChannelActivityChart({
  channelId,
  channelName,
  refreshKey = 0,
}: {
  channelId: number;
  channelName: string;
  refreshKey?: number;
}) {
  const { mode } = useThemeMode();
  const [activity, setActivity] = useState<ChannelActivity | null>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<ChannelActivity>(`/api/analytics/channel-growth/${channelId}`, {
      timeoutMs: 10000,
      signal: controller.signal,
    })
      .then((res) => {
        if (!controller.signal.aborted) setActivity(res);
      })
      .catch(() => undefined);
    return () => {
      controller.abort();
    };
  }, [channelId, refreshKey]);

  const rows = useMemo(
    () => buildChartActivityRows(activity?.points ?? [], 30),
    [activity]
  );
  const stats = useMemo(() => summarizeChartActivity(rows), [rows]);

  const { viewsColor, pubsColor, gridStroke, tickColor } = useMemo(() => {
    const isDark = mode === "dark";
    return {
      viewsColor: isDark ? "#60a5fa" : "#2563eb",
      pubsColor: isDark ? "#34d399" : "#059669",
      gridStroke: isDark ? "rgba(255, 255, 255, 0.08)" : "rgba(15, 23, 42, 0.08)",
      tickColor: isDark ? "#9ca3af" : "#64748b",
    };
  }, [mode]);

  const viewsDomainMax = stats.maxViews > 0 ? Math.ceil(stats.maxViews * 1.15) : 100;
  const pubsDomainMax = Math.max(2, stats.maxPublished + 1);

  return (
    <div
      className="rounded-element border border-hairline bg-subtle px-3.5 py-3"
      aria-label={`${channelName} 30-day publication count and views trend`}
    >
      <HStack justify="between" align="center" wrap="wrap" gap={2} className="mb-2">
        <Text type="supporting" weight="medium" color="secondary">
          30-day views &amp; publications
        </Text>
        <HStack gap={3} align="center" wrap="wrap">
          <HStack gap={1.5} align="center">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: viewsColor }}
            />
            <Text type="supporting" color="secondary">
              Views
            </Text>
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              <Num>{formatCompactViews(stats.totalViews)}</Num>
            </Text>
          </HStack>
          <HStack gap={1.5} align="center">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: pubsColor }}
            />
            <Text type="supporting" color="secondary">
              Published
            </Text>
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              <Num>{stats.totalPublished}</Num>
            </Text>
          </HStack>
        </HStack>
      </HStack>

      <div className="h-[156px] w-full">
        {mounted ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={rows}
              margin={{ top: 6, right: 4, left: -14, bottom: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                vertical={false}
                stroke={gridStroke}
              />
              <XAxis
                dataKey="shortDate"
                interval={6}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: tickColor }}
                dy={4}
              />
              <YAxis
                yAxisId="views"
                tickLine={false}
                axisLine={false}
                width={44}
                domain={[0, viewsDomainMax]}
                tickFormatter={formatCompactViews}
                tick={{ fontSize: 11, fill: tickColor }}
              />
              <YAxis
                yAxisId="pubs"
                orientation="right"
                allowDecimals={false}
                tickLine={false}
                axisLine={false}
                width={26}
                domain={[0, pubsDomainMax]}
                tick={{ fontSize: 11, fill: tickColor }}
              />
              <Tooltip
                cursor={{ stroke: gridStroke, strokeWidth: 1 }}
                content={
                  <ActivityTooltip
                    viewsColor={viewsColor}
                    pubsColor={pubsColor}
                  />
                }
              />
              <Line
                yAxisId="views"
                type="monotone"
                dataKey="views"
                name="Views"
                stroke={viewsColor}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0, fill: viewsColor }}
                isAnimationActive={false}
              />
              <Line
                yAxisId="pubs"
                type="monotone"
                dataKey="published_count"
                name="Published"
                stroke={pubsColor}
                strokeWidth={2}
                dot={stats.totalPublished > 0 ? { r: 2, strokeWidth: 0, fill: pubsColor } : false}
                activeDot={{ r: 4, strokeWidth: 0, fill: pubsColor }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-full w-full" />
        )}
      </div>
    </div>
  );
}

export default memo(ChannelActivityChart);
