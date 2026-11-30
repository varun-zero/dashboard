"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Clapperboard, DollarSign, Gauge, FlaskConical, RadioTower, Settings2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { CredentialStatus, Quota } from "@/types";

const NAV = [
  { href: "/", label: "Overview", icon: Gauge },
  { href: "/research", label: "Research", icon: FlaskConical },
  { href: "/queue", label: "Upload Queue", icon: Clapperboard },
  { href: "/campaigns", label: "Campaigns", icon: DollarSign },
  { href: "/channels", label: "Channels", icon: Settings2 },
];

function Meter({ label, used, limit }: { label: string; used: number | null; limit: number | null }) {
  const pct = used != null && limit != null && limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
  return (
    <div>
      <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.06em]">
        <span className="text-secondary">{label}</span>
        <span className="tabular-nums text-ink">
          {used ?? "--"}<span className="text-quiet">/{limit ?? "--"}</span>
        </span>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded-[4px] bg-hairline">
        <div className="h-full bg-signal transition-all" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function Sidebar() {
  const pathname = usePathname();
  const [quota, setQuota] = useState<Quota | null>(null);
  const [credentials, setCredentials] = useState<CredentialStatus | null>(null);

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
        }
      } catch {
        /* values stay as -- when the API is unreachable */
      }
    };
    void load();
    const timer = window.setInterval(load, 30000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, [pathname]);

  return (
    <aside className="sticky top-0 flex h-screen w-[232px] shrink-0 flex-col border-r border-hairline bg-rail">
      <Link href="/" className="flex h-14 items-center gap-2.5 border-b border-hairline px-5">
        <span className="flex h-7 w-7 items-center justify-center rounded-[7px] bg-signal text-white">
          <RadioTower size={15} />
        </span>
        <span className="text-[13px] font-semibold tracking-[-0.02em] text-ink">YT COMMAND</span>
      </Link>

      <nav className="flex-1 px-3 py-5">
        <ul className="space-y-1">
          {NAV.map((item) => {
            const active = pathname === item.href;
            const Icon = item.icon;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className={`flex h-9 items-center gap-2.5 rounded-[8px] px-3 text-[13px] transition-colors ${
                    active ? "bg-signal-soft font-medium text-signal" : "text-secondary hover:bg-hover hover:text-ink"
                  }`}
                >
                  <Icon size={15} strokeWidth={1.8} />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="p-3">
        <div className="rounded-card border border-hairline bg-surface px-3.5 py-3 shadow-card">
          <div className="mb-3 font-mono text-[10px] font-semibold uppercase tracking-[0.06em] text-secondary">
            API Quota · PT
          </div>
          <div className="space-y-3">
            <Meter label="Uploads" used={quota?.uploads_used ?? null} limit={quota?.upload_limit ?? null} />
            <Meter label="Searches" used={quota?.searches_used ?? null} limit={quota?.search_limit ?? null} />
            <Meter label="General" used={quota?.general_units_used ?? null} limit={quota?.general_limit ?? null} />
          </div>
          <div className="mt-3 border-t border-hairline pt-2.5 font-mono text-[10px] tabular-nums text-secondary">
            {credentials?.connected_channels ?? 0} ch connected
          </div>
        </div>
      </div>
    </aside>
  );
}
