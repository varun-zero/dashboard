"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  FileVideo,
  RefreshCw,
  ScanLine,
  Send,
  Sparkles,
  Trash2,
  UploadCloud,
  ExternalLink,
} from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Divider } from "@astryxdesign/core/Divider";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Link } from "@astryxdesign/core/Link";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { API_BASE, apiFetch, apiUpload } from "@/lib/api";
import GeminiModal from "@/components/GeminiModal";
import GeminiAuditSection from "@/components/GeminiAuditSection";
import VideoPreview from "@/components/VideoPreview";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  LoadingState,
  NoticeBanner,
  Num,
  PageHeader,
  Panel,
  PanelHeader,
  Select,
  Textarea,
  formatTime,
} from "@/components/ui";
import type {
  Channel,
  Clip,
  HealthStatus,
  LocalFile,
  MediaProbe,
  PulseCutOpenResult,
  UploadResult,
} from "@/types";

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
  const [pulsecutAvailable, setPulsecutAvailable] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [chans, clipList, files, health] = await Promise.all([
        apiFetch<Channel[]>("/api/channels"),
        apiFetch<Clip[]>("/api/queue/clips"),
        apiFetch<LocalFile[]>("/api/queue/local-files"),
        apiFetch<HealthStatus>("/api/health"),
      ]);
      setChannels(chans);
      setClips(clipList);
      setLocalFiles(files);
      setPulsecutAvailable(Boolean(health.pulsecut_available));
      setChannelId((current) => current ?? chans[0]?.id ?? null);
      setSelectedId((current) => current ?? clipList[0]?.id ?? null);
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

  const selected = clips.find((clip) => clip.id === selectedId) ?? null;

  useEffect(() => {
    if (!selected) {
      setTitle("");
      setDescription("");
      setTags("");
      setPrivacy("public");
      setProbe(null);
      return;
    }
    setTitle(selected.title);
    setDescription(selected.description);
    setTags(selected.tags.join(", "));
    setPrivacy(selected.privacy_status);
  }, [selected?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async <T,>(task: () => Promise<T>, message: string | ((value: T) => string)) => {
    setBusy(true);
    setError(null);
    setNotice(null);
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
    void run(
      () =>
        apiFetch<Clip>("/api/queue/attach", {
          method: "POST",
          body: JSON.stringify({ channel_id: channelId, file_name: fileName }),
        }),
      `Attached ${fileName}`
    );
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
    void run(
      () =>
        apiFetch<Clip>(`/api/queue/clips/${selected.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            title,
            description,
            tags: tags
              .split(",")
              .map((tag) => tag.trim())
              .filter(Boolean),
            privacy_status: privacy,
          }),
        }),
      "Clip metadata saved."
    );
  };

  const runProbe = () => {
    if (!selected) return;
    void run(
      async () => {
        const result = await apiFetch<MediaProbe>(`/api/queue/clips/${selected.id}/probe`, {
          method: "POST",
        });
        setProbe(result);
        return result;
      },
      () => "Media probe completed."
    );
  };

  const schedule = () => {
    if (!selected) return;
    void run(
      () => apiFetch<Clip>(`/api/queue/clips/${selected.id}/schedule`, { method: "POST" }),
      (updated) => `Scheduled for ${formatTime(updated.scheduled_publish_at)}`
    );
  };

  const upload = () => {
    if (!selected) return;
    const clipId = selected.id;
    void run(
      () => apiFetch<UploadResult>(`/api/queue/clips/${clipId}/upload`, { method: "POST" }),
      (result) => `Published YouTube ID ${result.youtube_video_id}`
    );
  };

  const remove = (clip: Clip) =>
    run(() => apiFetch(`/api/queue/clips/${clip.id}`, { method: "DELETE" }), "Clip removed.");

  const openInPulseCut = (clip: Clip) =>
    run(
      () =>
        apiFetch<PulseCutOpenResult>(
          `/api/queue/clips/${clip.id}/open-in-pulsecut`,
          { method: "POST" }
        ),
      (result) => `Opened in PulseCut: ${result.project_path}`
    );

  const applyTitleTags = (clip: Clip) => {
    setTitle(clip.title);
    setTags(clip.tags.join(", "));
    void run(
      () =>
        apiFetch<Clip>(`/api/queue/clips/${clip.id}`, {
          method: "PATCH",
          body: JSON.stringify({ title: clip.title, tags: clip.tags }),
        }),
      "Applied Gemini title and tags to clip."
    );
  };

  return (
    <>
      <PageHeader
        title="Upload Queue"
        subtitle="Attach rendered 9:16 edits, run visual QC & Gemini audit, and publish on schedule."
        right={<Badge tone="neutral">{clips.length} in queue</Badge>}
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <NoticeBanner message={notice} onDismiss={() => setNotice(null)} />

      {loading ? (
        <Panel>
          <LoadingState />
        </Panel>
      ) : channels.length === 0 ? (
        <Panel>
          <EmptyState title="No channels yet" description="Add a channel first to attach and publish edits." />
        </Panel>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[360px_minmax(0,1fr)]">
          <VStack gap={4}>
            <Panel>
              <PanelHeader title="Attach Edit" />
              <VStack gap={4} padding={4}>
                <Field label="Channel">
                  <Select
                    value={channelId ?? ""}
                    onChange={(e) => setChannelId(Number(e.target.value))}
                  >
                    {channels.map((channel) => (
                      <option key={channel.id} value={channel.id}>
                        {channel.name}
                      </option>
                    ))}
                  </Select>
                </Field>

                <Field label="Ready Edits">
                  {localFiles.length === 0 ? (
                    <div className="flex h-16 items-center justify-center rounded-element border border-hairline bg-subtle">
                      <Text type="supporting" color="secondary">
                        No files in storage/ready_edits
                      </Text>
                    </div>
                  ) : (
                    <ul className="space-y-2">
                      {localFiles.map((item) => (
                        <li
                          key={item.file_name}
                          className="flex items-center gap-2.5 rounded-element border border-hairline bg-subtle px-3 py-2"
                        >
                          {item.contact_sheet_url ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={`${API_BASE}${item.contact_sheet_url}`}
                              alt="QC"
                              className="h-9 w-6 rounded-inner border border-hairline object-cover"
                            />
                          ) : (
                            <FileVideo size={15} className="shrink-0 text-secondary" />
                          )}
                          <div className="min-w-0 flex-1">
                            <div className="truncate font-mono text-[12px] text-ink">
                              {item.file_name}
                            </div>
                            <HStack gap={2} align="center">
                              <Text type="supporting" color="secondary" hasTabularNumbers>
                                {(item.size_bytes / 1048576).toFixed(1)} MB
                              </Text>
                              {item.contact_sheet_url && (
                                <Link
                                  href={`${API_BASE}${item.contact_sheet_url}`}
                                  download
                                  type="supporting"
                                >
                                  Contact sheet
                                </Link>
                              )}
                            </HStack>
                          </div>
                          <Button
                            size="sm"
                            variant="primary"
                            label="Attach"
                            isDisabled={busy}
                            onClick={() => attach(item.file_name)}
                          />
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
                    className="w-full text-[12px] text-secondary file:mr-2 file:h-8 file:rounded-inner file:border file:border-hairline file:bg-surface file:px-3 file:text-[12px] file:font-medium file:text-ink"
                  />
                </Field>

                <Button
                  variant="primary"
                  width="100%"
                  label="Upload edit"
                  icon={<UploadCloud size={14} />}
                  isDisabled={busy || !file}
                  isLoading={busy}
                  onClick={uploadFile}
                />
              </VStack>
            </Panel>

            <Panel>
              <PanelHeader title={`Queue (${clips.length})`} />
              {clips.length === 0 ? (
                <EmptyState
                  title="Queue is empty"
                  description="Promote a viral lead from Research or attach a ready .mp4 edit above."
                />
              ) : (
                <ul className="divide-y divide-hairline">
                  {clips.map((clip) => {
                    const channel = channels.find((c) => c.id === clip.channel_id);
                    const isSelected = selectedId === clip.id;
                    return (
                      <li key={clip.id}>
                        <div className="flex items-start">
                        <button
                          type="button"
                          onClick={() => setSelectedId(clip.id)}
                          className={`flex min-w-0 flex-1 items-start gap-2.5 px-4 py-3 text-left transition-colors ${
                            isSelected ? "bg-hover" : "hover:bg-subtle"
                          }`}
                        >
                          <div className="min-w-0 flex-1">
                            <div className="truncate text-[13px] font-medium text-ink">
                              {clip.title || "Untitled clip"}
                            </div>
                            <Text type="supporting" color="secondary">
                              {channel?.name ?? clip.channel_id}
                            </Text>
                            <HStack gap={1} wrap="wrap" className="mt-1.5">
                              <Badge
                                tone={
                                  clip.status === "published"
                                    ? "ok"
                                    : clip.status === "failed"
                                      ? "danger"
                                      : clip.status === "approved"
                                        ? "signal"
                                        : "neutral"
                                }
                              >
                                {clip.status}
                              </Badge>
                              {clip.gemini_verdict !== "pending" && (
                                <Badge tone={clip.gemini_verdict === "approved" ? "ok" : "warn"}>
                                  {clip.gemini_verdict} {clip.gemini_score ?? ""}
                                </Badge>
                              )}
                            </HStack>
                          </div>
                          {clip.scheduled_publish_at && (
                            <CalendarClock size={14} className="mt-0.5 shrink-0 text-signal" />
                          )}
                        </button>
                        {pulsecutAvailable && clip.local_file_path ? (
                          <button
                            type="button"
                            title="Open in PulseCut"
                            aria-label="Open in PulseCut"
                            disabled={busy}
                            onClick={(event) => {
                              event.stopPropagation();
                              openInPulseCut(clip);
                            }}
                            className="m-2 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] border border-hairline bg-surface text-secondary transition-colors hover:border-signal/40 hover:text-signal disabled:opacity-50"
                          >
                            <ExternalLink size={14} />
                          </button>
                        ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Panel>
          </VStack>

          <Panel className="min-h-[460px]">
            <PanelHeader
              title={selected ? `Edit #${selected.id}` : "QC & Review"}
              right={
                selected ? (
                  <IconButton
                    size="sm"
                    variant="destructive"
                    label={`Delete clip #${selected.id}`}
                    tooltip="Delete clip"
                    icon={<Trash2 size={14} />}
                    isDisabled={busy}
                    onClick={() => void remove(selected)}
                  />
                ) : undefined
              }
            />
            {!selected ? (
              <EmptyState
                title="No item selected"
                description="Select a clip from the queue on the left to inspect media, run Gemini audit, or publish."
              />
            ) : (
              <div className="grid gap-5 p-4 md:grid-cols-[220px_minmax(0,1fr)]">
                <VStack gap={3}>
                  <VideoPreview
                    src={
                      selected.local_file_path
                        ? `/media/${encodeURIComponent(
                            selected.local_file_path.split(/[\\/]/).pop() || ""
                          )}`
                        : null
                    }
                    title={selected.title}
                  />
                  <Button
                    variant="secondary"
                    width="100%"
                    label="Probe media"
                    icon={<ScanLine size={14} />}
                    isDisabled={busy}
                    onClick={runProbe}
                  />
                  {probe && (
                    <div className="rounded-element border border-hairline bg-subtle p-3 font-mono text-[11px] tabular-nums">
                      <ProbeRow label="Resolution" value={`${probe.width}x${probe.height}`} />
                      <ProbeRow label="Duration" value={`${probe.duration_sec}s`} />
                      <ProbeRow label="FPS" value={probe.fps ?? "--"} />
                      <ProbeRow
                        label="Shorts"
                        value={probe.is_short_eligible ? "YES" : "NO"}
                        ok={probe.is_short_eligible}
                      />
                    </div>
                  )}
                </VStack>

                <VStack gap={4}>
                  <GeminiAuditSection
                    clip={selected}
                    onOpenReview={() => setGeminiClip(selected)}
                    onApplyTitleTags={applyTitleTags}
                  />
                  <Field label="Title">
                    <Input
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      maxLength={100}
                    />
                  </Field>
                  <Field label="Description">
                    <Textarea
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      className="h-16"
                    />
                  </Field>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Field label="Tags">
                      <Input value={tags} onChange={(e) => setTags(e.target.value)} />
                    </Field>
                    <Field label="Privacy">
                      <Select value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
                        <option value="public">public</option>
                        <option value="unlisted">unlisted</option>
                        <option value="private">private</option>
                      </Select>
                    </Field>
                  </div>
                  <div>
                    <Button
                      variant="secondary"
                      label="Save metadata"
                      isDisabled={busy}
                      onClick={saveMetadata}
                    />
                  </div>

                  <Divider />

                  <HStack wrap="wrap" align="center" gap={2}>
                    <Button
                      size="sm"
                      variant="secondary"
                      label="Gemini review"
                      icon={<Sparkles size={14} />}
                      onClick={() => setGeminiClip(selected)}
                    />
                    {selected.gemini_verdict !== "pending" && (
                      <Badge tone={selected.gemini_verdict === "approved" ? "ok" : "signal"}>
                        {selected.gemini_verdict} {selected.gemini_score ?? "--"}/10
                      </Badge>
                    )}
                  </HStack>

                  {selected.gemini_notes && (
                    <Banner
                      status="info"
                      title="Gemini audit notes"
                      description={selected.gemini_notes}
                    />
                  )}

                  <Divider />

                  <HStack wrap="wrap" align="center" gap={3}>
                    <Button
                      size="sm"
                      variant="secondary"
                      label="Auto-slot"
                      icon={<RefreshCw size={13} />}
                      isDisabled={busy}
                      onClick={schedule}
                    />
                    <Text type="supporting" color="secondary" hasTabularNumbers>
                      {selected.scheduled_publish_at
                        ? formatTime(selected.scheduled_publish_at)
                        : "Unscheduled"}
                    </Text>
                    <Button
                      size="sm"
                      variant="primary"
                      label="Upload to YouTube"
                      icon={<Send size={13} />}
                      isDisabled={
                        busy ||
                        !channels.find((c) => c.id === selected.channel_id)?.is_authenticated
                      }
                      onClick={upload}
                    />
                  </HStack>

                  {selected.error_log && (
                    <Banner status="error" title="Upload error" description={selected.error_log} />
                  )}
                  {selected.youtube_video_id && (
                    <Banner
                      status="success"
                      title={`Published to YouTube (${selected.youtube_video_id})`}
                    />
                  )}
                </VStack>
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
          setNotice("Gemini verdict applied.");
        }}
      />
    </>
  );
}

function ProbeRow({
  label,
  value,
  ok,
}: {
  label: string;
  value: string | number;
  ok?: boolean;
}) {
  return (
    <div className="flex justify-between py-0.5">
      <span className="text-secondary">{label}</span>
      <span className={ok === undefined ? "text-ink" : ok ? "text-ok" : "text-danger"}>
        <Num>{value}</Num>
      </span>
    </div>
  );
}
