"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { CircleUserRound } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge } from "./ui";
import type { CredentialStatus, Quota } from "@/types";

const LABELS: Record<string, string> = {
  "/": "Overview",
  "/research": "Research",
  "/queue": "Upload Queue",
  "/campaigns": "Campaigns",
  "/channels": "Channels",
};

export default function Topbar() {
  const pathname = usePathname();
  const [quota, setQuota] = useState<Quota | null>(null);
  const [credentials, setCredentials] = useState<CredentialStatus | null>(null);
  const [online, setOnline] = useState(false);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const [q, c] = await Promise.all([
          apiFetch<Quota>("/api/analytics/quota"),
          apiFetch<CredentialStatus>("/api/channels/credentials/status"),
        ]);
        if (mounted) {
          setQuota(q);
          setCredentials(c);
          setOnline(true);
        }
      } catch {
        if (mounted) setOnline(false);
      }
    };
    void load();
    const timer = window.setInterval(load, 30000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 flex h-14 shrink-0 items-center justify-between gap-4 border-b border-hairline bg-canvas px-8">
      <span className="text-[13px] font-medium text-ink">{LABELS[pathname] ?? "Overview"}</span>
      <div className="flex items-center gap-2">
        <Badge tone={online ? "ok" : "danger"}>
          <span className={`h-1.5 w-1.5 rounded-full ${online ? "bg-ok" : "bg-danger"}`} />
          {online ? "API online" : "API offline"}
        </Badge>
        <Badge tone="neutral">
          <span className="tabular-nums text-ink">{quota?.uploads_remaining ?? "--"}</span> uploads left
        </Badge>
        <Badge tone={credentials?.client_secrets_present ? "ok" : "danger"}>
          {credentials?.client_secrets_present ? "Credentials ready" : "Credentials missing"}
        </Badge>
        <Link
          href="/channels"
          aria-label="Channels"
          className="ml-1 flex h-7 w-7 items-center justify-center rounded-full border border-hairline bg-surface text-secondary transition-colors hover:border-strong hover:text-ink"
        >
          <CircleUserRound size={15} strokeWidth={1.8} />
        </Link>
      </div>
    </header>
  );
}
