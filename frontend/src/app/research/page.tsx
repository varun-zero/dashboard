"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Link2, Radar, Save, ScanLine } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, EmptyState, ErrorBanner, Field, Input, LoadingState, Num, PageHeader, Panel, PanelHeader, Select, Textarea, formatNumber } from "@/components/ui";
import type { ActionResult, Channel, Lead } from "@/types";

export default function ResearchPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [channelId, setChannelId] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [maxResults, setMaxResults] = useState("15");
  const [minRatio, setMinRatio] = useState("2");
  const [url, setUrl] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<Lead | null>(null);
  const [notes, setNotes] = useState("");
  const [hook, setHook] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadLeads = useCallback(async (channel?: number | null, status?: string) => {
    const params = new URLSearchParams();
    const cid = channel ?? channelId;
    const st = status ?? statusFilter;
    if (cid) params.set("channel_id", String(cid));
    if (st) params.set("status", st);
    const suffix = params.size ? `?${params.toString()}` : "";
    return apiFetch<Lead[]>(`/api/research/leads${suffix}`);
  }, [channelId, statusFilter]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const chans = await apiFetch<Channel[]>("/api/channels");
      setChannels(chans);
      const initial = channelId ?? chans[0]?.id ?? null;
      setChannelId(initial);
      setLeads(await loadLeads(initial));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { void load(); }, [load]);

  const refresh = async (nextChannel?: number | null, nextStatus?: string) => {
    try {
      setLeads(await loadLeads(nextChannel, nextStatus));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const run = async <T,>(task: () => Promise<T>, message: (value: T) => string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const value = await task();
      setNotice(message(value));
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const scan = () => {
    if (!channelId) return;
    void run(() => apiFetch<ActionResult>("/api/research/scan", {
      method: "POST",
      body: JSON.stringify({
        channel_id: channelId,
        query: query.trim() || undefined,
        max_results: Number(maxResults),
        min_ratio: Number(minRatio),
      }),
    }), (result) => result.message);
  };

  const inspect = () => {
    if (!channelId || !url.trim()) return;
    void run(() => apiFetch<Lead>("/api/research/inspect", {
      method: "POST",
      body: JSON.stringify({ channel_id: channelId, url: url.trim() }),
    }), () => "Lead saved");
    setUrl("");
  };

  const promote = (lead: Lead) => run(
    () => apiFetch<ActionResult>(`/api/research/leads/${lead.id}/promote`, { method: "POST" }),
    (result) => result.message
  );

  const setLeadStatus = (lead: Lead, status: string) => run(
    () => apiFetch<Lead>(`/api/research/leads/${lead.id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    () => `Marked ${status}`
  );

  const saveNotes = () => {
    if (!selected) return;
    const id = selected.id;
    void run(() => apiFetch<Lead>(`/api/research/leads/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ transcript_or_notes: notes, hook_breakdown: hook }),
    }), () => "Notes saved");
  };

  return (
    <>
      <PageHeader title="Research" right={<Badge tone="neutral">0 API units</Badge>} />
      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      {notice && <div className="mb-4 rounded-[8px] border border-ok-border bg-ok-bg px-3 py-2 font-mono text-[11px] text-ok">{notice}</div>}

      {loading ? (
        <Panel><LoadingState /></Panel>
      ) : channels.length === 0 ? (
        <Panel><EmptyState>No channels yet</EmptyState></Panel>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
            <Panel>
              <PanelHeader title="Outlier Scanner" />
              <div className="space-y-4 p-4">
                <Field label="Target Channel">
                  <Select value={channelId ?? ""} onChange={(e) => {
                    const next = Number(e.target.value);
                    setChannelId(next);
                    void refresh(next);
                  }}>
                    {channels.map((channel) => <option key={channel.id} value={channel.id}>{channel.name}</option>)}
                  </Select>
                </Field>
                <Field label="Query">
                  <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. aviation close calls" />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Max Results"><Input type="number" min={1} max={50} value={maxResults} onChange={(e) => setMaxResults(e.target.value)} /></Field>
                  <Field label="Min Ratio"><Input type="number" min={0} step="0.5" value={minRatio} onChange={(e) => setMinRatio(e.target.value)} /></Field>
                </div>
                <Button variant="primary" onClick={scan} disabled={busy || !channelId}>
                  <ScanLine size={14} /> Run outlier scan
                </Button>
              </div>
            </Panel>

            <Panel>
              <PanelHeader title="Manual URL Inspect" />
              <div className="space-y-4 p-4">
                <Field label="Reference URL">
                  <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.youtube.com/shorts/..." />
                </Field>
                <Button onClick={inspect} disabled={busy || !url.trim()}>
                  <Link2 size={14} /> Inspect & save lead
                </Button>
              </div>
            </Panel>
          </div>

          <Panel>
            <PanelHeader
              title="Leads"
              right={<Select value={statusFilter} onChange={(e) => {
                setStatusFilter(e.target.value);
                void refresh(undefined, e.target.value);
              }} className="h-7 w-36 text-[11px]">
                <option value="">All statuses</option>
                <option value="new">New</option>
                <option value="saved">Saved</option>
                <option value="promoted">Promoted</option>
                <option value="dismissed">Dismissed</option>
              </Select>}
            />
            {leads.length === 0 ? (
              <EmptyState>No leads yet</EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] border-collapse text-left">
                  <thead>
                    <tr className="border-b border-hairline bg-subtle text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">
                      <th className="px-4 py-2.5">Lead</th>
                      <th className="px-3 py-2.5">Creator</th>
                      <th className="px-3 py-2.5 text-right">Views</th>
                      <th className="px-3 py-2.5 text-right">Ratio</th>
                      <th className="px-3 py-2.5 text-right">Length</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leads.map((lead) => (
                      <tr key={lead.id} className="border-b border-hairline text-[12px] hover:bg-hover">
                        <td className="max-w-[260px] px-4 py-2.5">
                          <button className="truncate text-left font-medium text-ink hover:text-signal" onClick={() => {
                            setSelected(lead);
                            setNotes(lead.transcript_or_notes);
                            setHook(lead.hook_breakdown);
                          }}>{lead.source_title}</button>
                          <a href={lead.source_url} target="_blank" rel="noreferrer" className="mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] text-quiet hover:text-signal">
                            source <ArrowUpRight size={10} />
                          </a>
                        </td>
                        <td className="px-3 py-2.5 text-secondary">{lead.creator_name || "--"}</td>
                        <td className="px-3 py-2.5 text-right"><Num>{formatNumber(lead.views)}</Num></td>
                        <td className="px-3 py-2.5 text-right"><Num className="text-signal">{lead.outlier_ratio.toFixed(2)}x</Num></td>
                        <td className="px-3 py-2.5 text-right"><Num>{lead.duration_sec}s</Num></td>
                        <td className="px-3 py-2.5"><Badge tone={lead.status === "promoted" ? "ok" : lead.status === "dismissed" ? "danger" : lead.status === "saved" ? "signal" : "neutral"}>{lead.status}</Badge></td>
                        <td className="px-3 py-2.5 text-right">
                          <div className="flex justify-end gap-1.5">
                            <Button size="sm" variant="primary" disabled={busy || lead.status === "promoted"} onClick={() => promote(lead)}>Promote</Button>
                            <Button size="sm" disabled={busy} onClick={() => setLeadStatus(lead, lead.status === "saved" ? "new" : "saved")}>{lead.status === "saved" ? "Unsave" : "Save"}</Button>
                            <Button size="sm" variant="danger" disabled={busy} onClick={() => setLeadStatus(lead, "dismissed")}>Dismiss</Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {selected && (
            <Panel>
              <PanelHeader title={`Concept · ${selected.source_title}`} right={<Button size="sm" onClick={() => setSelected(null)}>Close</Button>} />
              <div className="space-y-3 p-4">
                <Field label="Notes"><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} className="h-24 font-mono text-[11px]" /></Field>
                <Field label="Hook"><Textarea value={hook} onChange={(e) => setHook(e.target.value)} className="h-16 font-mono text-[11px]" /></Field>
                <div className="flex justify-end"><Button size="sm" variant="primary" onClick={saveNotes} disabled={busy}><Save size={13} /> Save</Button></div>
              </div>
            </Panel>
          )}
        </div>
      )}
    </>
  );
}
