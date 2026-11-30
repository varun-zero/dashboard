"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarClock, FileVideo, RefreshCw, ScanLine, Send, Sparkles, Trash2, UploadCloud } from "lucide-react";
import { apiFetch, apiUpload } from "@/lib/api";
import GeminiModal from "@/components/GeminiModal";
import VideoPreview from "@/components/VideoPreview";
import { Badge, Button, EmptyState, ErrorBanner, Field, Input, LoadingState, Num, PageHeader, Panel, PanelHeader, Select, Textarea, formatTime } from "@/components/ui";
import type { Channel, Clip, LocalFile, MediaProbe, UploadResult } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function QueuePage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [clips, setClips] = useState<Clip[]>([]);
  const [localFiles, setLocalFiles] = useState<LocalFile[]>([]);
  const [channelId, setChannelId] = useState<number | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [geminiClip, setGeminiClip] = useState<Clip | null>(null);
  const [probe, setProbe] = useState<MediaProbe | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [privacy, setPrivacy] = useState("public");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [chans, clipList, files] = await Promise.all([
        apiFetch<Channel[]>("/api/channels"),
        apiFetch<Clip[]>("/api/queue/clips"),
        apiFetch<LocalFile[]>("/api/queue/local-files"),
      ]);
      setChannels(chans);
      setClips(clipList);
      setLocalFiles(files);
      setChannelId((current) => current ?? chans[0]?.id ?? null);
      setSelectedId((current) => current ?? clipList[0]?.id ?? null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const selected = clips.find((clip) => clip.id === selectedId) ?? null;

  useEffect(() => {
    if (!selected) {
      setTitle(""); setDescription(""); setTags(""); setPrivacy("public"); setProbe(null);
      return;
    }
    setTitle(selected.title);
    setDescription(selected.description);
    setTags(selected.tags.join(", "));
    setPrivacy(selected.privacy_status);
  }, [selected?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async <T,>(task: () => Promise<T>, message: string | ((value: T) => string)) => {
    setBusy(true); setError(null); setNotice(null);
    try {
      const value = await task();
      setNotice(typeof message === "function" ? message(value) : message);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const attach = (fileName: string) => {
    if (!channelId) return;
    void run(() => apiFetch<Clip>("/api/queue/attach", {
      method: "POST", body: JSON.stringify({ channel_id: channelId, file_name: fileName }),
    }), `Attached ${fileName}`);
  };

  const uploadFile = () => {
    if (!channelId || !file) return;
    const form = new FormData();
    form.append("channel_id", String(channelId));
    form.append("file", file);
    void run(() => apiUpload<Clip>("/api/queue/upload-file", form), `Uploaded ${file.name}`);
    setFile(null);
  };

  const saveMetadata = () => {
    if (!selected) return;
    void run(() => apiFetch<Clip>(`/api/queue/clips/${selected.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        title, description,
        tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
        privacy_status: privacy,
      }),
    }), "Saved");
  };

  const runProbe = () => {
    if (!selected) return;
    void run(async () => {
      const result = await apiFetch<MediaProbe>(`/api/queue/clips/${selected.id}/probe`, { method: "POST" });
      setProbe(result);
      return result;
    }, () => "Probed");
  };

  const schedule = () => {
    if (!selected) return;
    void run(() => apiFetch<Clip>(`/api/queue/clips/${selected.id}/schedule`, { method: "POST" }),
      (updated) => formatTime(updated.scheduled_publish_at));
  };

  const upload = () => {
    if (!selected) return;
    const clipId = selected.id;
    void run(() => apiFetch<UploadResult>(`/api/queue/clips/${clipId}/upload`, { method: "POST" }),
      (result) => `${result.youtube_video_id}`);
  };

  const remove = (clip: Clip) => run(() => apiFetch(`/api/queue/clips/${clip.id}`, { method: "DELETE" }), "Deleted");

  return (
    <>
      <PageHeader title="Upload Queue" right={<Badge tone="neutral">{clips.length} in queue</Badge>} />
      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      {notice && <div className="mb-4 rounded-[8px] border border-ok-border bg-ok-bg px-3 py-2 font-mono text-[11px] text-ok">{notice}</div>}

      {loading ? (
        <Panel><LoadingState /></Panel>
      ) : channels.length === 0 ? (
        <Panel><EmptyState>No channels yet</EmptyState></Panel>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[360px_minmax(0,1fr)]">
          <div className="space-y-4">
            <Panel>
              <PanelHeader title="Attach Edit" />
              <div className="space-y-4 p-4">
                <Field label="Channel">
                  <Select value={channelId ?? ""} onChange={(e) => setChannelId(Number(e.target.value))}>
                    {channels.map((channel) => <option key={channel.id} value={channel.id}>{channel.name}</option>)}
                  </Select>
                </Field>
                <Field label="Ready Edits">
                  {localFiles.length === 0 ? (
                    <div className="flex h-16 items-center justify-center rounded-[8px] border border-hairline bg-subtle font-mono text-[10px] uppercase tracking-[0.06em] text-quiet">No files</div>
                  ) : (
                    <ul className="space-y-1.5">
                      {localFiles.map((item) => (
                        <li key={item.file_name} className="flex items-center gap-2 rounded-[8px] border border-hairline bg-subtle px-2.5 py-2">
                          {item.contact_sheet_url ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={`${API_BASE}${item.contact_sheet_url}`} alt="QC" className="h-9 w-6 rounded-[4px] border border-hairline object-cover" />
                          ) : <FileVideo size={14} className="shrink-0 text-secondary" />}
                          <div className="min-w-0 flex-1">
                            <div className="truncate font-mono text-[11px] text-ink">{item.file_name}</div>
                            <div className="font-mono text-[10px] tabular-nums text-quiet"><Num>{(item.size_bytes / 1048576).toFixed(1)}</Num> MB</div>
                            {item.contact_sheet_url && (
                              <a href={`${API_BASE}${item.contact_sheet_url}`} download className="font-mono text-[10px] text-signal hover:underline">Contact sheet</a>
                            )}
                          </div>
                          <Button size="sm" variant="primary" disabled={busy} onClick={() => attach(item.file_name)}>Attach</Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </Field>
                <Field label="Local .mp4">
                  <input
                    type="file"
                    accept=".mp4,video/mp4"
                    onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                    className="w-full font-mono text-[10px] text-secondary file:mr-2 file:h-8 file:rounded-[7px] file:border file:border-hairline file:bg-surface file:px-2 file:text-[11px] file:text-ink"
                  />
                </Field>
                <Button variant="primary" className="w-full" onClick={uploadFile} disabled={busy || !file}>
                  <UploadCloud size={14} /> Upload edit
                </Button>
              </div>
            </Panel>

            <Panel>
              <PanelHeader title={`Queue (${clips.length})`} />
              {clips.length === 0 ? (
                <EmptyState>No items</EmptyState>
              ) : (
                <ul className="divide-y divide-hairline">
                  {clips.map((clip) => {
                    const channel = channels.find((c) => c.id === clip.channel_id);
                    return (
                      <li key={clip.id}>
                        <button
                          onClick={() => setSelectedId(clip.id)}
                          className={`flex w-full items-start gap-2 px-4 py-3 text-left transition-colors ${selectedId === clip.id ? "bg-signal-soft" : "hover:bg-hover"}`}
                        >
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-[12px] font-medium text-ink">{clip.title || "Untitled"}</div>
                            <div className="mt-0.5 font-mono text-[10px] text-quiet">{channel?.name ?? clip.channel_id}</div>
                            <div className="mt-1.5 flex flex-wrap gap-1.5">
                              <Badge tone={clip.status === "published" ? "ok" : clip.status === "failed" ? "danger" : clip.status === "approved" ? "signal" : "neutral"}>{clip.status}</Badge>
                              {clip.gemini_verdict !== "pending" && <Badge tone={clip.gemini_verdict === "approved" ? "ok" : "warn"}>{clip.gemini_verdict} {clip.gemini_score ?? ""}</Badge>}
                            </div>
                          </div>
                          {clip.scheduled_publish_at && <CalendarClock size={13} className="mt-1 text-signal" />}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Panel>
          </div>

          <Panel className="min-h-[460px]">
            <PanelHeader
              title={selected ? `Edit #${selected.id}` : "QC & Review"}
              right={selected ? <Button size="sm" variant="danger" onClick={() => remove(selected)} disabled={busy}><Trash2 size={13} /></Button> : undefined}
            />
            {!selected ? (
              <EmptyState>No item selected</EmptyState>
            ) : (
              <div className="grid gap-5 p-4 md:grid-cols-[220px_minmax(0,1fr)]">
                <div className="space-y-3">
                  <VideoPreview src={selected.local_file_path ? `/media/${encodeURIComponent(selected.local_file_path.split(/[\\/]/).pop() || "")}` : null} title={selected.title} />
                  <Button className="w-full" onClick={runProbe} disabled={busy}><ScanLine size={14} /> Probe</Button>
                  {probe && (
                    <div className="rounded-[8px] border border-hairline bg-subtle p-3 font-mono text-[10px] tabular-nums">
                      <Row label="Resolution" value={`${probe.width}x${probe.height}`} />
                      <Row label="Duration" value={`${probe.duration_sec}s`} />
                      <Row label="FPS" value={probe.fps ?? "--"} />
                      <Row label="Shorts" value={probe.is_short_eligible ? "YES" : "NO"} ok={probe.is_short_eligible} />
                    </div>
                  )}
                </div>

                <div className="space-y-4">
                  <Field label="Title"><Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={100} /></Field>
                  <Field label="Description"><Textarea value={description} onChange={(e) => setDescription(e.target.value)} className="h-16" /></Field>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Field label="Tags"><Input value={tags} onChange={(e) => setTags(e.target.value)} /></Field>
                    <Field label="Privacy">
                      <Select value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
                        <option value="public">public</option>
                        <option value="unlisted">unlisted</option>
                        <option value="private">private</option>
                      </Select>
                    </Field>
                  </div>
                  <Button onClick={saveMetadata} disabled={busy}>Save</Button>

                  <div className="flex flex-wrap items-center gap-2 border-t border-hairline pt-3">
                    <Button size="sm" onClick={() => setGeminiClip(selected)}><Sparkles size={13} /> Gemini Review</Button>
                    {selected.gemini_verdict !== "pending" && <Badge tone={selected.gemini_verdict === "approved" ? "ok" : "signal"}>{selected.gemini_verdict} {selected.gemini_score ?? "--"}/10</Badge>}
                  </div>
                  {selected.gemini_notes && <div className="rounded-[8px] border-l-2 border-signal bg-subtle px-3 py-2 text-[12px] text-secondary">{selected.gemini_notes}</div>}

                  <div className="flex flex-wrap items-center gap-2 border-t border-hairline pt-3">
                    <Button size="sm" onClick={schedule} disabled={busy}><RefreshCw size={13} /> Auto-slot</Button>
                    <span className="font-mono text-[11px] tabular-nums text-secondary">{selected.scheduled_publish_at ? formatTime(selected.scheduled_publish_at) : "--"}</span>
                    <Button size="sm" variant="primary" onClick={upload} disabled={busy || !channels.find((c) => c.id === selected.channel_id)?.is_authenticated}>
                      <Send size={13} /> Upload
                    </Button>
                  </div>
                  {selected.error_log && <div className="rounded-[8px] border border-danger-border bg-danger-bg px-3 py-2 font-mono text-[10px] text-danger">{selected.error_log}</div>}
                  {selected.youtube_video_id && <div className="font-mono text-[10px] text-ok">ID {selected.youtube_video_id}</div>}
                </div>
              </div>
            )}
          </Panel>
        </div>
      )}

      <GeminiModal
        clip={geminiClip}
        onClose={() => setGeminiClip(null)}
        onApplied={(updated) => {
          setClips((current) => current.map((clip) => (clip.id === updated.id ? updated : clip)));
          setNotice("Verdict applied");
        }}
      />
    </>
  );
}

function Row({ label, value, ok }: { label: string; value: string | number; ok?: boolean }) {
  return (
    <div className="flex justify-between py-0.5">
      <span className="text-secondary">{label}</span>
      <span className={ok === undefined ? "text-ink" : ok ? "text-ok" : "text-danger"}>{value}</span>
    </div>
  );
}
