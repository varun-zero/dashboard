"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { CircleUserRound, Moon, Sun } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
import { StatusDot } from "@astryxdesign/core/StatusDot";
import { Text } from "@astryxdesign/core/Text";
import { TopNav } from "@astryxdesign/core/TopNav";
import { useThemeMode } from "@/components/AstryxProviders";
import { apiFetch } from "@/lib/api";
import type { CredentialStatus, HealthStatus, Quota } from "@/types";

const LABELS: Record<string, string> = {
  "/": "Overview",
  "/research": "Research",
  "/memory": "Memory & Lessons",
  "/queue": "Upload Queue",
  "/campaigns": "Campaigns",
  "/channels": "Channels",
};

type ApiState = "checking" | "online" | "busy" | "offline";

export default function Topbar() {
  const pathname = usePathname();
  const { mode, toggleMode } = useThemeMode();
  const [quota, setQuota] = useState<Quota | null>(null);
  const [credentials, setCredentials] = useState<CredentialStatus | null>(null);
  const [apiState, setApiState] = useState<ApiState>("checking");
  const failuresRef = useRef(0);

  useEffect(() => {
    let mounted = true;

    const load = async () => {
      try {
        const health = await apiFetch<HealthStatus>("/api/health", { timeoutMs: 4000 });
        if (!mounted) return;
        failuresRef.current = 0;
        setApiState(health.ok ? "online" : "offline");

        const [qRes, cRes] = await Promise.allSettled([
          apiFetch<Quota>("/api/analytics/quota", { timeoutMs: 8000 }),
          apiFetch<CredentialStatus>("/api/channels/credentials/status", { timeoutMs: 8000 }),
        ]);
        if (!mounted) return;
        if (qRes.status === "fulfilled") setQuota(qRes.value);
        if (cRes.status === "fulfilled") {
          setCredentials(cRes.value);
        } else if (health.ok) {
          setCredentials((current) =>
            current ?? {
              client_secrets_present: health.client_secrets_present,
              client_secrets_path: "",
              client_type: null,
              oauth_redirect_uri: "",
              connected_channels: 0,
            }
          );
        }
      } catch {
        if (!mounted) return;
        failuresRef.current += 1;
        setApiState(failuresRef.current >= 2 ? "offline" : "busy");
      }
    };

    void load();
    const timer = window.setInterval(load, 20000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, []);

  const dotVariant =
    apiState === "online" ? "success" : apiState === "offline" ? "error" : "warning";
  const apiLabel =
    apiState === "online"
      ? "API online"
      : apiState === "offline"
        ? "API offline"
        : apiState === "busy"
          ? "Reconnecting"
          : "Checking API";

  const credVariant =
    credentials === null ? "neutral" : credentials.client_secrets_present ? "success" : "error";
  const credLabel =
    credentials === null
      ? "OAuth --"
      : credentials.client_secrets_present
        ? "OAuth ready"
        : "OAuth missing";

  return (
    <TopNav
      label="Workspace navigation"
      heading={
        <Text type="label" weight="semibold">
          {LABELS[pathname] ?? "Overview"}
        </Text>
      }
      endContent={
        <HStack gap={3} align="center">
          <HStack gap={2} align="center" className="hidden sm:flex">
            <StatusDot variant={dotVariant} label={apiLabel} />
            <Text type="supporting" color="secondary" className="whitespace-nowrap">
              {apiLabel}
            </Text>
          </HStack>

          <Text
            type="supporting"
            color="secondary"
            hasTabularNumbers
            className="hidden whitespace-nowrap md:inline"
          >
            {quota?.uploads_remaining ?? "--"} uploads left
          </Text>

          <Badge variant={credVariant} label={credLabel} />

          <IconButton
            variant="ghost"
            size="sm"
            label={mode === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            tooltip={mode === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            icon={mode === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            onClick={toggleMode}
          />

          <IconButton
            variant="ghost"
            size="sm"
            href="/channels"
            label="Manage channels"
            tooltip="Manage channels"
            icon={<CircleUserRound size={16} />}
          />
        </HStack>
      }
    />
  );
}
