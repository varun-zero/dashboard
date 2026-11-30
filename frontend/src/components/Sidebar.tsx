"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { BookOpen, Clapperboard, DollarSign, FlaskConical, Gauge, RadioTower, Settings2 } from "lucide-react";
import { Card } from "@astryxdesign/core/Card";
import { Divider } from "@astryxdesign/core/Divider";
import { HStack } from "@astryxdesign/core/HStack";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { SideNav, SideNavHeading, SideNavItem, SideNavSection } from "@astryxdesign/core/SideNav";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import type { CredentialStatus, Quota } from "@/types";

const NAV = [
  { href: "/", label: "Overview", icon: Gauge },
  { href: "/research", label: "Research", icon: FlaskConical },
  { href: "/memory", label: "Memory & Lessons", icon: BookOpen },
  { href: "/queue", label: "Upload Queue", icon: Clapperboard },
  { href: "/campaigns", label: "Campaigns", icon: DollarSign },
  { href: "/channels", label: "Channels", icon: Settings2 },
];

function QuotaMeter({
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
    <VStack gap={1}>
      <HStack justify="between" align="center">
        <Text type="supporting" color="secondary">
          {label}
        </Text>
        <Text type="supporting" hasTabularNumbers>
          {used ?? "--"}
          <span className="text-secondary">/{limit ?? "--"}</span>
        </Text>
      </HStack>
      <ProgressBar
        label={`${label} daily API quota`}
        isLabelHidden
        value={safeVal}
        max={safeMax}
        variant={variant}
      />
    </VStack>
  );
}

export default function Sidebar() {
  const pathname = usePathname();
  const [quota, setQuota] = useState<Quota | null>(null);
  const [credentials, setCredentials] = useState<CredentialStatus | null>(null);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      const [qRes, cRes] = await Promise.allSettled([
        apiFetch<Quota>("/api/analytics/quota", { timeoutMs: 8000 }),
        apiFetch<CredentialStatus>("/api/channels/credentials/status", { timeoutMs: 8000 }),
      ]);
      if (!mounted) return;
      if (qRes.status === "fulfilled") setQuota(qRes.value);
      if (cRes.status === "fulfilled") setCredentials(cRes.value);
    };
    void load();
    const timer = window.setInterval(load, 30000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, [pathname]);

  return (
    <SideNav
      header={
        <SideNavHeading
          heading="YT Command"
          subheading="CutsFM Operations"
          headingHref="/"
          icon={
            <span className="flex h-7 w-7 items-center justify-center rounded-inner bg-accent text-on-accent">
              <RadioTower size={15} />
            </span>
          }
        />
      }
      footer={
        <Card variant="muted" padding={3} elevation="none">
          <VStack gap={3}>
            <HStack justify="between" align="center">
              <Text type="supporting" weight="semibold">
                API Quota
              </Text>
              <Text type="supporting" color="secondary">
                Resets PT
              </Text>
            </HStack>
            <VStack gap={2}>
              <QuotaMeter
                label="Uploads"
                used={quota?.uploads_used ?? null}
                limit={quota?.upload_limit ?? null}
              />
              <QuotaMeter
                label="Searches"
                used={quota?.searches_used ?? null}
                limit={quota?.search_limit ?? null}
              />
              <QuotaMeter
                label="General"
                used={quota?.general_units_used ?? null}
                limit={quota?.general_limit ?? null}
              />
            </VStack>
            <Divider />
            <Text type="supporting" color="secondary" hasTabularNumbers>
              {credentials?.connected_channels ?? 0} channel
              {(credentials?.connected_channels ?? 0) === 1 ? "" : "s"} connected
            </Text>
          </VStack>
        </Card>
      }
    >
      <SideNavSection title="Workspace" isHeaderHidden>
        {NAV.map((item) => {
          const Icon = item.icon;
          return (
            <SideNavItem
              key={item.href}
              href={item.href}
              label={item.label}
              icon={<Icon size={16} strokeWidth={1.8} />}
              isSelected={pathname === item.href}
            />
          );
        })}
      </SideNavSection>
    </SideNav>
  );
}
