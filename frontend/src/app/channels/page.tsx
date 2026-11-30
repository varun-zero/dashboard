"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Copy, KeyRound, Link2, Pencil, Plus, Save, Trash2, Unplug } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, EmptyState, ErrorBanner, Field, Input, LoadingState, PageHeader, Panel, PanelHeader, Select, Textarea } from "@/components/ui";
import type { Channel, CredentialStatus } from "@/types";

type Draft = {
  name: string;
  slug: string;
  niche_category: string;
  target_daily_uploads: number;
  slot_1_time: string;
  slot_2_time: string;
  timezone: string;
  gemini_rulebook: string;
};

const emptyDraft: Draft = {
  name: "", slug: "", niche_category: "", target_daily_uploads: 1,
  slot_1_time: "09:00", slot_2_time: "20:00",
  timezone: "America/New_York", gemini_rulebook: "",
};

const TIMEZONES = [
  "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
  "Europe/London", "Europe/Berlin", "Asia/Kolkata", "Asia/Singapore", "Australia/Sydney", "UTC",
];

export default function ChannelsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [credentials, setCredentials] = useState<CredentialStatus | null>(null);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [oauthBusy, setOauthBusy] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [list, status] = await Promise.all([
        apiFetch<Channel[]>("/api/channels"),
        apiFetch<CredentialStatus>("/api/channels/credentials/status"),
      ]);
      setChannels(list);
      setCredentials(status);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const params = new URLSearchParams(window.location.search);
    const oauth = params.get("oauth");
    if (oauth === "connected") setNotice("Connected");
    if (oauth === "denied") setError("OAuth denied");
  }, [load]);

  const runTask = async (task: () => Promise<unknown>, message: string) => {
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

  const save = async () => {
    if (!draft.name.trim()) return;
    setBusy(true); setError(null); setNotice(null);
    try {
      const payload = {
        name: draft.name,
        slug: draft.slug || undefined,
        niche_category: draft.niche_category || "General",
        target_daily_uploads: draft.target_daily_uploads,
        slot_1_time: draft.slot_1_time,
        slot_2_time: draft.slot_2_time,
        timezone: draft.timezone,
        gemini_rulebook: draft.gemini_rulebook,
      };
      if (editingId) {
        await apiFetch(`/api/channels/${editingId}`, { method: "PATCH", body: JSON.stringify(payload) });
        setNotice("Saved");
      } else {
        await apiFetch<Channel>("/api/channels", { method: "POST", body: JSON.stringify(payload) });
        setNotice("Created");
      }
      setDraft(emptyDraft);
      setEditingId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const edit = (channel: Channel) => {
    setEditingId(channel.id);
    setDraft({
      name: channel.name, slug: channel.slug, niche_category: channel.niche_category,
      target_daily_uploads: channel.target_daily_uploads,
      slot_1_time: channel.slot_1_time, slot_2_time: channel.slot_2_time,
      timezone: channel.timezone, gemini_rulebook: channel.gemini_rulebook,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const connect = async (channel: Channel) => {
    setOauthBusy(channel.id); setError(null); setNotice(null);
    try {
      const result = await apiFetch<{ authorization_url: string }>(`/api/channels/oauth/start?channel_id=${channel.id}`);
      window.location.assign(result.authorization_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setOauthBusy(null);
    }
  };

  const copyToken = async (channel: Channel) => {
    if (!channel.token_file_path) return;
    try {
      await navigator.clipboard.writeText(channel.token_file_path);
      setCopied(channel.id);
      window.setTimeout(() => setCopied(null), 1500);
    } catch {
      setError("Clipboard unavailable");
    }
  };

  return (
    <>
      <PageHeader
        title="Channels"
        right={<Badge tone={credentials?.client_secrets_present ? "ok" : "danger"}>
          <KeyRound size={11} /> {credentials?.client_secrets_present ? "Credentials ready" : "Credentials missing"}
        </Badge>}
      />
      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      {notice && <div className="mb-4 rounded-[8px] border border-ok-border bg-ok-bg px-3 py-2 font-mono text-[11px] text-ok">{notice}</div>}

      {loading ? (
        <Panel><LoadingState /></Panel>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
          <Panel>
            <PanelHeader title={editingId ? `Edit Channel #${editingId}` : "Add Channel"} />
            <div className="space-y-4 p-4">
              <Field label="Channel Name"><Input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Slug (Auto)"><Input value={draft.slug} onChange={(e) => setDraft({ ...draft, slug: e.target.value })} /></Field>
                <Field label="Niche Category"><Input value={draft.niche_category} onChange={(e) => setDraft({ ...draft, niche_category: e.target.value })} /></Field>
                <Field label="Daily Ramp">
                  <Select value={draft.target_daily_uploads} onChange={(e) => setDraft({ ...draft, target_daily_uploads: Number(e.target.value) })}>
                    <option value={1}>1 / day</option><option value={2}>2 / day</option>
                  </Select>
                </Field>
                <Field label="Timezone">
                  <Select value={draft.timezone} onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}>
                    {TIMEZONES.map((tz) => <option key={tz} value={tz}>{tz}</option>)}
                  </Select>
                </Field>
                <Field label="Slot 1"><Input type="time" value={draft.slot_1_time} onChange={(e) => setDraft({ ...draft, slot_1_time: e.target.value })} /></Field>
                <Field label="Slot 2"><Input type="time" value={draft.slot_2_time} onChange={(e) => setDraft({ ...draft, slot_2_time: e.target.value })} /></Field>
              </div>
              <Field label="Gemini Rulebook">
                <Textarea value={draft.gemini_rulebook} onChange={(e) => setDraft({ ...draft, gemini_rulebook: e.target.value })} className="h-36 font-mono text-[11px]" />
              </Field>
              <div className="flex gap-2">
                <Button variant="primary" onClick={save} disabled={busy || !draft.name.trim()}>
                  {editingId ? <Save size={14} /> : <Plus size={14} />} {editingId ? "Save channel" : "Save channel"}
                </Button>
                {editingId && <Button onClick={() => { setEditingId(null); setDraft(emptyDraft); }}>Cancel</Button>}
              </div>
            </div>
          </Panel>

          <Panel>
            <PanelHeader title={`Registered Channels · ${credentials?.connected_channels ?? 0} Connected`} />
            {channels.length === 0 ? (
              <EmptyState>No channels</EmptyState>
            ) : (
              <div className="divide-y divide-hairline">
                {channels.map((channel) => (
                  <div key={channel.id} className="p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <h3 className="text-[13px] font-semibold tracking-[-0.02em] text-ink">{channel.name}</h3>
                          <Badge tone={channel.is_authenticated ? "ok" : "danger"}>{channel.is_authenticated ? "Connected" : "Not linked"}</Badge>
                          {copied === channel.id && <Check size={13} className="text-ok" />}
                        </div>
                        <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.06em] text-secondary">
                          {channel.niche_category} <span className="text-hairline">·</span> {channel.target_daily_uploads}/day <span className="text-hairline">·</span> {channel.slot_1_time} {channel.timezone}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {channel.is_authenticated ? (
                          <>
                            <Button size="sm" onClick={() => runTask(() => apiFetch(`/api/channels/${channel.id}/sync-identity`, { method: "POST" }), "Synced")} disabled={busy}>Sync ID</Button>
                            <Button size="sm" variant="danger" onClick={() => runTask(() => apiFetch(`/api/channels/${channel.id}/disconnect`, { method: "POST" }), "Disconnected")} disabled={busy}><Unplug size={12} /> Disconnect</Button>
                          </>
                        ) : (
                          <Button size="sm" variant="primary" onClick={() => connect(channel)} disabled={!credentials?.client_secrets_present || oauthBusy === channel.id}>
                            <Link2 size={12} /> {oauthBusy === channel.id ? "Connecting" : "Connect YouTube"}
                          </Button>
                        )}
                        <Button size="sm" onClick={() => edit(channel)} disabled={busy}><Pencil size={12} /> Edit</Button>
                        <Button size="sm" variant="danger" onClick={() => runTask(() => apiFetch(`/api/channels/${channel.id}`, { method: "DELETE" }), "Deleted")} disabled={busy}><Trash2 size={12} /></Button>
                      </div>
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-2">
                      <div className="min-w-0 rounded-[8px] border border-hairline bg-subtle px-3 py-2">
                        <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">YouTube Channel ID</div>
                        <div className="mt-1 truncate font-mono text-[11px] text-ink">{channel.youtube_channel_id ?? "--"}</div>
                      </div>
                      <div className="min-w-0 rounded-[8px] border border-hairline bg-subtle px-3 py-2">
                        <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">
                          <span>Token File</span>
                        </div>
                        <div className="mt-1 flex items-center gap-2">
                          <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-ink">{channel.token_file_path ?? "--"}</span>
                          {channel.token_file_path && <button onClick={() => copyToken(channel)} className="text-quiet hover:text-ink" aria-label="Copy token path"><Copy size={12} /></button>}
                        </div>
                      </div>
                    </div>
                    {channel.gemini_rulebook && (
                      <details className="mt-2">
                        <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.06em] text-secondary hover:text-ink">Gemini Rulebook</summary>
                        <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded-[8px] border border-hairline bg-subtle p-3 font-mono text-[10px] leading-relaxed text-secondary">{channel.gemini_rulebook}</pre>
                      </details>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      )}
    </>
  );
}
