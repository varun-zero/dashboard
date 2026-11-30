"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUpRight,
  AtSign,
  Filter,
  Hash,
  Link2,
  Plus,
  Save,
  ScanLine,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Divider } from "@astryxdesign/core/Divider";
import { HStack } from "@astryxdesign/core/HStack";
import { Link } from "@astryxdesign/core/Link";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import {
  DEFAULT_EXCLUDE_INPUT,
  WATCHLIST_PACKS,
  filterPodcastLibrary,
  formatCompactNumber,
  formatPodcastCategoryLabel,
  formatRejectionSummary,
  formatRelativeAge,
  formatVelocity,
  getChannelPreset,
  getClipScoreTone,
  isSafeHttpUrl,
  mergeChipInput,
  parseCommaTerms,
} from "@/lib/researchHelpers";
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
  formatNumber,
} from "@/components/ui";
import type {
  ActionResult,
  Channel,
  DiscoveryLibrary,
  DurationBand,
  Lead,
  LeadSortBy,
  ScanJob,
  ScanRequestPayload,
  SourceMode,
  UploadWindow,
} from "@/types";

const MODE_TABS: Array<{ id: SourceMode; label: string; icon: typeof Hash }> = [
  { id: "channel_shorts", label: "Channel /shorts", icon: AtSign },
  { id: "hashtag", label: "Hashtags", icon: Hash },
  { id: "search", label: "Filtered Search", icon: Search },
  { id: "url", label: "Manual URL", icon: Link2 },
];

const UPLOAD_WINDOWS: Array<{ id: UploadWindow; label: string }> = [
  { id: "24h", label: "24h" },
  { id: "7d", label: "7d" },
  { id: "30d", label: "30d" },
  { id: "90d", label: "90d" },
  { id: "any", label: "Any" },
];

const VIEW_PRESETS = [
  { value: 10_000, label: "10K" },
  { value: 50_000, label: "50K" },
  { value: 100_000, label: "100K" },
  { value: 500_000, label: "500K" },
  { value: 1_000_000, label: "1M" },
];

export default function ResearchPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [channelId, setChannelId] = useState<number | null>(null);

  // Discovery mode & inputs (Channel /shorts Watchlist is default high-signal mode)
  const [mode, setMode] = useState<SourceMode>("channel_shorts");
  const [hashtagChips, setHashtagChips] = useState<string[]>([]);
  const [hashtagDraft, setHashtagDraft] = useState("");
  const [handleChips, setHandleChips] = useState<string[]>([]);
  const [handleDraft, setHandleDraft] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [manualUrl, setManualUrl] = useState("");

  // Discovery filters
  const [uploadWindow, setUploadWindow] = useState<UploadWindow>("30d");
  const [minViews, setMinViews] = useState("50000");
  const [minRatio, setMinRatio] = useState("2.0");
  const [durationBand, setDurationBand] = useState<DurationBand>("sweet_spot");
  const [scanSortBy, setScanSortBy] = useState<LeadSortBy>("clip_score");
  const [shortsOnly, setShortsOnly] = useState(true);
  const [englishOnly, setEnglishOnly] = useState(true);
  const [excludeInput, setExcludeInput] = useState(DEFAULT_EXCLUDE_INPUT);
  const [maxResults, setMaxResults] = useState("15");

  // Curated Discovery Library (famous podcasts & hashtag packs)
  const [library, setLibrary] = useState<DiscoveryLibrary | null>(null);
  const [podcastCategory, setPodcastCategory] = useState<string>("all");
  const [podcastFilter, setPodcastFilter] = useState<string>("");

  // Table filters
  const [statusFilter, setStatusFilter] = useState("");
  const [tableSortBy, setTableSortBy] = useState<LeadSortBy>("clip_score");
  const [tableShortsOnly, setTableShortsOnly] = useState(false);

  // Background scan job state
  const [activeJob, setActiveJob] = useState<ScanJob | null>(null);
  const [lastRejectionSummary, setLastRejectionSummary] = useState<string>("");
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Concept notes editor + thumbnail hover modal
  const [selected, setSelected] = useState<Lead | null>(null);
  const [notes, setNotes] = useState("");
  const [hook, setHook] = useState("");
  const [hoveredThumb, setHoveredThumb] = useState<Lead | null>(null);

  // General UI state
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const activeChannel = useMemo(
    () => channels.find((item) => item.id === channelId) ?? null,
    [channels, channelId]
  );

  const channelPreset = useMemo(() => getChannelPreset(activeChannel), [activeChannel]);

  const applyChannelPreset = useCallback((channel: Channel | null) => {
    const preset = getChannelPreset(channel);
    setHashtagChips(preset.hashtags.slice(0, 2));
    setHandleChips(preset.handles);
    setExcludeInput(preset.defaultExcludeTerms.join(", "));
  }, []);

  const hashtagChipSet = useMemo(() => new Set(hashtagChips), [hashtagChips]);
  const handleChipSet = useMemo(
    () => new Set(handleChips.map((item) => item.toLowerCase())),
    [handleChips]
  );

  const filteredPodcasts = useMemo(
    () => filterPodcastLibrary(library?.podcasts ?? [], podcastCategory, podcastFilter),
    [library, podcastCategory, podcastFilter]
  );

  const activeWatchlistPacks = useMemo(
    () =>
      library?.watchlist_packs?.length
        ? library.watchlist_packs
        : WATCHLIST_PACKS.map((p) => ({
            ...p,
            channel_fit: p.id,
            description: "",
          })),
    [library]
  );

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => () => stopPolling(), [stopPolling]);

  const loadLeads = useCallback(
    async (opts?: {
      channel?: number | null;
      status?: string;
      sortBy?: LeadSortBy;
      onlyShorts?: boolean;
    }) => {
      const params = new URLSearchParams();
      const cid = opts?.channel !== undefined ? opts.channel : channelId;
      const st = opts?.status !== undefined ? opts.status : statusFilter;
      const sort = opts?.sortBy !== undefined ? opts.sortBy : tableSortBy;
      const onlyShorts = opts?.onlyShorts !== undefined ? opts.onlyShorts : tableShortsOnly;

      if (cid) params.set("channel_id", String(cid));
      if (st) params.set("status", st);
      if (sort) params.set("sort_by", sort);
      if (onlyShorts) params.set("shorts_only", "true");
      params.set("limit", "250");

      return apiFetch<Lead[]>(`/api/research/leads?${params.toString()}`, { timeoutMs: 12000 });
    },
    [channelId, statusFilter, tableSortBy, tableShortsOnly]
  );

  const refresh = useCallback(
    async (opts?: {
      channel?: number | null;
      status?: string;
      sortBy?: LeadSortBy;
      onlyShorts?: boolean;
    }) => {
      try {
        const rows = await loadLeads(opts);
        setLeads(rows);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [loadLeads]
  );

  useEffect(() => {
    let cancelled = false;
    const init = async () => {
      setLoading(true);
      try {
        const [chans, lib] = await Promise.all([
          apiFetch<Channel[]>("/api/channels", { timeoutMs: 10000 }),
          apiFetch<DiscoveryLibrary>("/api/research/library", { timeoutMs: 8000 }).catch(() => null),
        ]);
        if (cancelled) return;
        setChannels(chans);
        if (lib) setLibrary(lib);
        const initialChannel = chans[0] ?? null;
        const initialId = initialChannel?.id ?? null;
        setChannelId(initialId);
        if (initialChannel) {
          applyChannelPreset(initialChannel);
        }
        const initialLeads = await loadLeads({
          channel: initialId,
          status: "",
          sortBy: "clip_score",
          onlyShorts: false,
        });
        if (cancelled) return;
        setLeads(initialLeads);
        setError(null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void init();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onChannelChange = (nextId: number) => {
    setChannelId(nextId);
    const nextChannel = channels.find((item) => item.id === nextId) ?? null;
    applyChannelPreset(nextChannel);
    setSelected(null);
    void refresh({ channel: nextId });
  };

  const commitHashtagDraft = () => {
    if (!hashtagDraft.trim()) return;
    setHashtagChips((prev) => mergeChipInput(prev, hashtagDraft, "hashtag"));
    setHashtagDraft("");
  };

  const commitHandleDraft = () => {
    if (!handleDraft.trim()) return;
    setHandleChips((prev) => mergeChipInput(prev, handleDraft, "handle"));
    setHandleDraft("");
  };

  const pollScanJob = useCallback(
    (scanId: string, targetChannelId: number) => {
      const tick = async () => {
        try {
          const job = await apiFetch<ScanJob>(`/api/research/scans/${scanId}`, { timeoutMs: 10000 });
          setActiveJob(job);
          if (job.status === "completed") {
            stopPolling();
            setLastRejectionSummary(formatRejectionSummary(job.rejected_breakdown));
            setNotice(job.message || `Saved ${job.created} new Shorts leads.`);
            await refresh({ channel: targetChannelId });
            return;
          }
          if (job.status === "failed") {
            stopPolling();
            setError(job.error || job.message || "Discovery scan failed.");
            return;
          }
          pollTimerRef.current = setTimeout(() => void tick(), 800);
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          if (msg.includes("404") || msg.toLowerCase().includes("not found")) {
            stopPolling();
            setActiveJob(null);
            setError(msg);
          } else {
            pollTimerRef.current = setTimeout(() => void tick(), 1500);
          }
        }
      };
      void tick();
    },
    [refresh, stopPolling]
  );

  const isScanRunning =
    activeJob !== null && (activeJob.status === "queued" || activeJob.status === "running");

  const startDiscoveryScan = async () => {
    if (!channelId || isScanRunning) return;
    setError(null);
    setNotice(null);
    setLastRejectionSummary("");

    const finalHashtags = hashtagDraft.trim()
      ? mergeChipInput(hashtagChips, hashtagDraft, "hashtag")
      : hashtagChips;
    const finalHandles = handleDraft.trim()
      ? mergeChipInput(handleChips, handleDraft, "handle")
      : handleChips;

    if (mode === "hashtag") {
      if (hashtagDraft.trim()) {
        setHashtagChips(finalHashtags);
        setHashtagDraft("");
      }
      if (finalHashtags.length === 0) {
        setError("Add at least one hashtag (or click a starter preset below) before scanning.");
        return;
      }
    } else if (mode === "search") {
      if (searchQuery.trim().length < 2) {
        setError("Enter a search query (at least 2 characters) for Filtered Search.");
        return;
      }
    } else if (mode === "channel_shorts") {
      if (handleDraft.trim()) {
        setHandleChips(finalHandles);
        setHandleDraft("");
      }
      if (finalHandles.length === 0) {
        setError("Add at least one @handle or channel URL before scanning.");
        return;
      }
    }

    const payload: ScanRequestPayload = {
      channel_id: channelId,
      source_mode: mode,
      hashtags: mode === "hashtag" ? finalHashtags : [],
      handles: mode === "channel_shorts" ? finalHandles : [],
      query: mode === "search" ? searchQuery.trim() : undefined,
      upload_window: uploadWindow,
      min_views: Math.max(0, Number(minViews) || 0),
      min_ratio: Math.max(0, Number(minRatio) || 0),
      duration_band: durationBand,
      sort_by: scanSortBy,
      shorts_only: shortsOnly,
      locale: "US",
      english_only: englishOnly,
      exclude_terms: parseCommaTerms(excludeInput),
      max_results: Math.min(40, Math.max(1, Number(maxResults) || 15)),
    };

    try {
      stopPolling();
      const job = await apiFetch<ScanJob>("/api/research/scans", {
        method: "POST",
        body: JSON.stringify(payload),
        timeoutMs: 12000,
      });
      setActiveJob(job);
      pollScanJob(job.scan_id, channelId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const runAction = async <T,>(task: () => Promise<T>, message: (value: T) => string) => {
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

  const inspectManualUrl = () => {
    if (!channelId || !manualUrl.trim()) return;
    const target = manualUrl.trim();
    void runAction(
      () =>
        apiFetch<Lead>("/api/research/inspect", {
          method: "POST",
          body: JSON.stringify({ channel_id: channelId, url: target }),
          timeoutMs: 30000,
        }),
      (lead) => `Saved "${lead.source_title}" (${formatCompactNumber(lead.views)} views)`
    );
    setManualUrl("");
  };

  const promote = (lead: Lead) =>
    runAction(
      () => apiFetch<ActionResult>(`/api/research/leads/${lead.id}/promote`, { method: "POST" }),
      (result) => result.message
    );

  const setLeadStatus = (lead: Lead, status: Lead["status"]) =>
    runAction(
      () =>
        apiFetch<Lead>(`/api/research/leads/${lead.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status }),
        }),
      () => `Marked lead #${lead.id} as ${status}`
    );

  const saveNotes = () => {
    if (!selected) return;
    const id = selected.id;
    void runAction(
      () =>
        apiFetch<Lead>(`/api/research/leads/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ transcript_or_notes: notes, hook_breakdown: hook }),
        }),
      () => "Concept notes saved."
    );
  };

  const dismissOldAndNonShorts = () => {
    if (!channelId) return;
    void runAction(
      () =>
        apiFetch<ActionResult>("/api/research/leads/bulk-dismiss", {
          method: "POST",
          body: JSON.stringify({
            channel_id: channelId,
            non_shorts_only: true,
            older_than_days: 90,
          }),
        }),
      (result) => {
        const total = result.count ?? 0;
        return total > 0
          ? `Dismissed ${total} old (>90d) or non-Short lead${total === 1 ? "" : "s"}.`
          : "No old (>90d) or non-Short leads to dismiss.";
      }
    );
  };

  const dismissVisibleNew = () => {
    const ids = leads.filter((l) => l.status === "new").map((l) => l.id);
    if (ids.length === 0) return;
    void runAction(
      () =>
        apiFetch<ActionResult>("/api/research/leads/bulk-dismiss", {
          method: "POST",
          body: JSON.stringify({ channel_id: channelId, lead_ids: ids }),
        }),
      (result) => result.message
    );
  };

  const purgeDismissed = () => {
    if (!channelId) return;
    void runAction(
      () =>
        apiFetch<ActionResult>(`/api/research/leads/dismissed?channel_id=${channelId}`, {
          method: "DELETE",
        }),
      (result) => result.message
    );
  };

  const progressPct = useMemo(() => {
    if (!activeJob) return 0;
    if (activeJob.status === "completed") return 100;
    if (activeJob.total_candidates > 0) {
      return Math.min(
        96,
        Math.max(12, Math.round((activeJob.checked / activeJob.total_candidates) * 100))
      );
    }
    return activeJob.stage === "discovering" ? 18 : 10;
  }, [activeJob]);

  const { newLeadCount, dismissedLeadCount } = useMemo(() => {
    let nextNew = 0;
    let nextDismissed = 0;
    for (const lead of leads) {
      if (lead.status === "new") nextNew += 1;
      else if (lead.status === "dismissed") nextDismissed += 1;
    }
    return { newLeadCount: nextNew, dismissedLeadCount: nextDismissed };
  }, [leads]);

  return (
    <>
      <PageHeader
        title="Research"
        subtitle="Discover high-velocity 9:16 YouTube Shorts outliers with zero YouTube Data API quota."
        right={
          <HStack gap={2} align="center">
            <Badge tone="ok">9:16 Shorts Engine</Badge>
            <Badge tone="neutral">0 API units</Badge>
          </HStack>
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <NoticeBanner
        message={notice}
        description={lastRejectionSummary ? `Filtered out: ${lastRejectionSummary}` : undefined}
        onDismiss={() => setNotice(null)}
      />

      {loading ? (
        <Panel>
          <LoadingState />
        </Panel>
      ) : channels.length === 0 ? (
        <Panel>
          <EmptyState
            title="No channels yet"
            description="Seed or create a channel first before running Shorts discovery."
          />
        </Panel>
      ) : (
        <VStack gap={5}>
          {/* Discovery Engine Control Panel */}
          <Panel>
            <PanelHeader
              title="Shorts Outlier Discovery Engine"
              right={
                <HStack gap={2} align="center">
                  <Text type="supporting" color="secondary" className="hidden sm:inline">
                    Channel
                  </Text>
                  <Select
                    aria-label="Target Channel"
                    value={channelId ?? ""}
                    onChange={(e) => onChannelChange(Number(e.target.value))}
                    className="h-8 w-44 text-[12px]"
                  >
                    {channels.map((channel) => (
                      <option key={channel.id} value={channel.id}>
                        {channel.name}
                      </option>
                    ))}
                  </Select>
                </HStack>
              }
            />

            <VStack gap={4} padding={5}>
              {/* 4 Astryx Mode Tabs */}
              <TabList
                aria-label="Discovery source mode"
                size="sm"
                hasDivider
                value={mode}
                onChange={(next) => {
                  setMode(next as SourceMode);
                  setError(null);
                }}
              >
                {MODE_TABS.map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <Tab
                      key={tab.id}
                      value={tab.id}
                      label={tab.label}
                      icon={<Icon size={14} />}
                    />
                  );
                })}
              </TabList>

              {/* Mode-Specific Primary Input */}
              {mode === "hashtag" && (
                <VStack gap={3}>
                  <HStack justify="between" align="center" wrap="wrap" gap={2}>
                    <Text type="supporting" weight="medium" color="secondary">
                      Hashtag Targets
                    </Text>
                    <Button
                      size="sm"
                      variant="ghost"
                      label={`Load ${activeChannel?.name || "channel"} pack`}
                      icon={<Sparkles size={13} />}
                      onClick={() => setHashtagChips(channelPreset.hashtags)}
                    />
                  </HStack>

                  <div className="flex min-h-[44px] flex-wrap items-center gap-1.5 rounded-element border border-hairline bg-subtle px-2.5 py-1.5 focus-within:border-strong focus-within:ring-2 focus-within:ring-accent/20">
                    {hashtagChips.map((tag) => (
                      <Token
                        key={tag}
                        label={`#${tag}`}
                        size="sm"
                        color="orange"
                        onRemove={() =>
                          setHashtagChips((prev) => prev.filter((item) => item !== tag))
                        }
                      />
                    ))}
                    <input
                      value={hashtagDraft}
                      onChange={(e) => setHashtagDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === ",") {
                          e.preventDefault();
                          commitHashtagDraft();
                        } else if (
                          e.key === "Backspace" &&
                          !hashtagDraft &&
                          hashtagChips.length > 0
                        ) {
                          setHashtagChips((prev) => prev.slice(0, -1));
                        }
                      }}
                      onBlur={commitHashtagDraft}
                      aria-label="Add hashtag target"
                      placeholder={
                        hashtagChips.length === 0
                          ? "Type hashtag & press Enter (e.g. podcastclips, aitools)"
                          : "Add another hashtag..."
                      }
                      className="min-w-[180px] flex-1 bg-transparent py-1 font-mono text-[12px] text-ink outline-none placeholder:text-secondary/70"
                    />
                  </div>

                  <HStack wrap="wrap" align="center" gap={2}>
                    <Text type="supporting" color="secondary">
                      Quick tags:
                    </Text>
                    {channelPreset.hashtags.map((tag) => {
                      const alreadyAdded = hashtagChipSet.has(tag);
                      return (
                        <Token
                          key={tag}
                          label={`#${tag}`}
                          size="sm"
                          color={alreadyAdded ? "orange" : "default"}
                          icon={!alreadyAdded ? <Plus size={11} /> : undefined}
                          onClick={() =>
                            setHashtagChips((prev) =>
                              alreadyAdded ? prev.filter((t) => t !== tag) : [...prev, tag]
                            )
                          }
                        />
                      );
                    })}
                  </HStack>

                  {library && library.hashtag_packs.length > 0 && (
                    <div className="rounded-element border border-hairline bg-subtle/60 p-3">
                      <VStack gap={3}>
                        <HStack justify="between" align="center" wrap="wrap" gap={2}>
                          <Text type="supporting" weight="medium" color="secondary">
                            Curated Hashtag Library ({library.hashtag_packs.length} packs)
                          </Text>
                          <Text type="supporting" color="secondary">
                            Click a pack to load all tags or toggle individual hashtags
                          </Text>
                        </HStack>
                        <div className="grid gap-2.5 md:grid-cols-2">
                          {library.hashtag_packs.map((pack) => (
                            <div
                              key={pack.id}
                              className="rounded-inner border border-hairline bg-surface p-2.5"
                            >
                              <HStack justify="between" align="center" gap={2} className="mb-1.5">
                                <Text type="supporting" weight="medium" maxLines={1}>
                                  {pack.label}
                                </Text>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  label="Load pack"
                                  onClick={() => setHashtagChips(pack.hashtags)}
                                />
                              </HStack>
                              <div className="flex flex-wrap gap-1.5">
                                {pack.hashtags.map((tag) => {
                                  const active = hashtagChipSet.has(tag);
                                  return (
                                    <Token
                                      key={`${pack.id}-${tag}`}
                                      label={`#${tag}`}
                                      size="sm"
                                      color={active ? "orange" : "default"}
                                      icon={!active ? <Plus size={11} /> : undefined}
                                      onClick={() =>
                                        setHashtagChips((prev) =>
                                          active ? prev.filter((t) => t !== tag) : [...prev, tag]
                                        )
                                      }
                                    />
                                  );
                                })}
                              </div>
                            </div>
                          ))}
                        </div>
                      </VStack>
                    </div>
                  )}
                </VStack>
              )}

              {mode === "search" && (
                <VStack gap={2}>
                  <HStack justify="between" align="center" wrap="wrap" gap={2}>
                    <Text type="supporting" weight="medium" color="secondary">
                      YouTube Shorts Search Query (Required)
                    </Text>
                    <Button
                      size="sm"
                      variant="ghost"
                      label={`Use sample: "${channelPreset.sampleQuery}"`}
                      onClick={() => setSearchQuery(channelPreset.sampleQuery)}
                    />
                  </HStack>
                  <Input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void startDiscoveryScan();
                    }}
                    aria-label="YouTube Shorts search query"
                    placeholder={`e.g. ${channelPreset.sampleQuery}`}
                  />
                  <Text type="supporting" color="secondary">
                    Uses native YouTube Shorts + upload-window URL filters (sp) before strict 9:16
                    verification. Blank queries are blocked.
                  </Text>
                </VStack>
              )}

              {mode === "channel_shorts" && (
                <VStack gap={3}>
                  <HStack justify="between" align="center" wrap="wrap" gap={2}>
                    <VStack gap={0.5}>
                      <Text type="supporting" weight="medium" color="secondary">
                        Multi-Channel /shorts Watchlist ({handleChips.length} active)
                      </Text>
                      <Text type="supporting" color="secondary">
                        Scans the last ~30 Shorts per handle, computes each channel&apos;s own median
                        views, and surfaces ≥2× outliers across the pack.
                      </Text>
                    </VStack>
                    <HStack gap={1.5} align="center" wrap="wrap">
                      {activeWatchlistPacks.map((pack) => (
                        <Button
                          key={pack.id}
                          size="sm"
                          variant={
                            pack.channel_fit === (activeChannel?.slug || "").toLowerCase()
                              ? "secondary"
                              : "ghost"
                          }
                          label={pack.label}
                          icon={<Sparkles size={13} />}
                          onClick={() => setHandleChips(pack.handles)}
                        />
                      ))}
                      {handleChips.length > 0 && (
                        <Button
                          size="sm"
                          variant="ghost"
                          label="Clear"
                          onClick={() => setHandleChips([])}
                        />
                      )}
                    </HStack>
                  </HStack>

                  <div className="flex min-h-[44px] flex-wrap items-center gap-1.5 rounded-element border border-hairline bg-subtle px-2.5 py-1.5 focus-within:border-strong focus-within:ring-2 focus-within:ring-accent/20">
                    {handleChips.map((handle) => (
                      <Token
                        key={handle}
                        label={handle}
                        size="sm"
                        color="orange"
                        onRemove={() =>
                          setHandleChips((prev) => prev.filter((item) => item !== handle))
                        }
                      />
                    ))}
                    <input
                      value={handleDraft}
                      onChange={(e) => setHandleDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === ",") {
                          e.preventDefault();
                          commitHandleDraft();
                        } else if (
                          e.key === "Backspace" &&
                          !handleDraft &&
                          handleChips.length > 0
                        ) {
                          setHandleChips((prev) => prev.slice(0, -1));
                        }
                      }}
                      onBlur={commitHandleDraft}
                      aria-label="Add channel handle"
                      placeholder="Paste comma-separated @handles or channel URLs & press Enter (e.g. @ChrisWilliamson, @TheoVon)"
                      className="min-w-[230px] flex-1 bg-transparent py-1 font-mono text-[12px] text-ink outline-none placeholder:text-secondary/70"
                    />
                  </div>

                  {library && library.podcasts.length > 0 ? (
                    <div className="rounded-element border border-hairline bg-subtle/60 p-3">
                      <VStack gap={3}>
                        <HStack justify="between" align="center" wrap="wrap" gap={2}>
                          <HStack align="center" gap={1.5} wrap="wrap">
                            <Text type="supporting" weight="medium" color="secondary">
                              Famous Podcasts Library ({filteredPodcasts.length}/{library.podcasts.length})
                            </Text>
                            {["all", ...(library.podcast_categories ?? [])].map((cat) => (
                              <Token
                                key={cat}
                                label={formatPodcastCategoryLabel(cat)}
                                size="sm"
                                color={podcastCategory === cat ? "orange" : "default"}
                                onClick={() => setPodcastCategory(cat)}
                              />
                            ))}
                          </HStack>
                          <Input
                            value={podcastFilter}
                            onChange={(e) => setPodcastFilter(e.target.value)}
                            aria-label="Filter famous podcasts"
                            placeholder="Filter podcast or host..."
                            className="h-7 w-48 text-[12px]"
                          />
                        </HStack>

                        <div className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto pr-1">
                          {filteredPodcasts.map((pod) => {
                            const alreadyAdded = handleChipSet.has(pod.handle.toLowerCase());
                            return (
                              <Token
                                key={pod.handle}
                                label={`${pod.name} · ${pod.handle}`}
                                size="sm"
                                color={alreadyAdded ? "orange" : "default"}
                                icon={!alreadyAdded ? <Plus size={11} /> : undefined}
                                onClick={() =>
                                  setHandleChips((prev) =>
                                    alreadyAdded
                                      ? prev.filter(
                                          (h) => h.toLowerCase() !== pod.handle.toLowerCase()
                                        )
                                      : [...prev, pod.handle]
                                  )
                                }
                              />
                            );
                          })}
                        </div>
                      </VStack>
                    </div>
                  ) : (
                    <HStack wrap="wrap" align="center" gap={2}>
                      <Text type="supporting" color="secondary">
                        {channelPreset.packName}:
                      </Text>
                      {channelPreset.handles.map((handle) => {
                        const alreadyAdded = handleChipSet.has(handle.toLowerCase());
                        return (
                          <Token
                            key={handle}
                            label={handle}
                            size="sm"
                            color={alreadyAdded ? "orange" : "default"}
                            icon={!alreadyAdded ? <Plus size={11} /> : undefined}
                            onClick={() =>
                              setHandleChips((prev) =>
                                alreadyAdded
                                  ? prev.filter((h) => h.toLowerCase() !== handle.toLowerCase())
                                  : [...prev, handle]
                              )
                            }
                          />
                        );
                      })}
                    </HStack>
                  )}
                </VStack>
              )}

              {mode === "url" && (
                <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <Field label="YouTube Short or Video URL">
                      <Input
                        value={manualUrl}
                        onChange={(e) => setManualUrl(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") inspectManualUrl();
                        }}
                        placeholder="https://www.youtube.com/shorts/..."
                      />
                    </Field>
                  </div>
                  <Button
                    variant="primary"
                    label="Inspect & save lead"
                    icon={<Link2 size={14} />}
                    isDisabled={busy || !manualUrl.trim() || !channelId}
                    isLoading={busy}
                    onClick={inspectManualUrl}
                  />
                </div>
              )}

              {/* Strict Multi-Filter Controls (for Discovery Modes) */}
              {mode !== "url" && (
                <VStack gap={4}>
                  <Divider />

                  <div className="grid gap-4 lg:grid-cols-12">
                    {/* Upload Window */}
                    <div className="lg:col-span-4">
                      <Text
                        type="supporting"
                        weight="medium"
                        color="secondary"
                        as="span"
                        className="mb-1.5 block"
                      >
                        Upload Window
                      </Text>
                      <SegmentedControl
                        label="Upload Window"
                        size="sm"
                        layout="fill"
                        value={uploadWindow}
                        onChange={(val) => setUploadWindow(val as UploadWindow)}
                      >
                        {UPLOAD_WINDOWS.map((win) => (
                          <SegmentedControlItem key={win.id} value={win.id} label={win.label} />
                        ))}
                      </SegmentedControl>
                    </div>

                    {/* Min Views + Presets */}
                    <div className="lg:col-span-5">
                      <HStack justify="between" align="center" className="mb-1.5">
                        <Text type="supporting" weight="medium" color="secondary">
                          Min Views Floor
                        </Text>
                        <HStack gap={1}>
                          {VIEW_PRESETS.map((preset) => (
                            <Token
                              key={preset.value}
                              size="sm"
                              color={Number(minViews) === preset.value ? "orange" : "default"}
                              label={preset.label}
                              onClick={() => setMinViews(String(preset.value))}
                            />
                          ))}
                        </HStack>
                      </HStack>
                      <Input
                        type="number"
                        min={0}
                        step={5000}
                        aria-label="Minimum views floor"
                        value={minViews}
                        onChange={(e) => setMinViews(e.target.value)}
                      />
                    </div>

                    {/* Duration Band */}
                    <div className="lg:col-span-3">
                      <Field label="Duration Band">
                        <Select
                          value={durationBand}
                          onChange={(e) => setDurationBand(e.target.value as DurationBand)}
                        >
                          <option value="sweet_spot">Sweet Spot (20–60s)</option>
                          <option value="ultra_short">Ultra-Short (≤25s)</option>
                          <option value="any_short">Any Short (≤180s)</option>
                        </Select>
                      </Field>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-12">
                    <div className="lg:col-span-3">
                      <Field label="Rank & Sort By">
                        <Select
                          value={scanSortBy}
                          onChange={(e) => setScanSortBy(e.target.value as LeadSortBy)}
                        >
                          <option value="clip_score">Perfect Clip Score (0-100)</option>
                          <option value="velocity">Velocity (Views / Day)</option>
                          <option value="outlier_ratio">Outlier Ratio (x)</option>
                          <option value="views">Total Views</option>
                          <option value="newest">Newest Upload</option>
                        </Select>
                      </Field>
                    </div>

                    <div className="lg:col-span-2">
                      <Field label="Min Ratio (x)">
                        <Input
                          type="number"
                          min={0}
                          step="0.5"
                          value={minRatio}
                          onChange={(e) => setMinRatio(e.target.value)}
                        />
                      </Field>
                    </div>

                    <div className="lg:col-span-2">
                      <Field label="Max Results">
                        <Input
                          type="number"
                          min={1}
                          max={40}
                          value={maxResults}
                          onChange={(e) => setMaxResults(e.target.value)}
                        />
                      </Field>
                    </div>

                    <div className="lg:col-span-5">
                      <Field label="Exclude Terms (comma)">
                        <Input
                          value={excludeInput}
                          onChange={(e) => setExcludeInput(e.target.value)}
                          placeholder="bollywood, doraemon, compilation, reaction, motivation, whatsapp status"
                        />
                      </Field>
                    </div>
                  </div>

                  <HStack align="center" gap={5} wrap="wrap">
                    <CheckboxInput
                      size="sm"
                      label="9:16 Only"
                      value={shortsOnly}
                      onChange={(checked) => setShortsOnly(checked)}
                    />
                    <CheckboxInput
                      size="sm"
                      label="English / US Feed Only"
                      value={englishOnly}
                      onChange={(checked) => setEnglishOnly(checked)}
                    />
                  </HStack>

                  {/* Action Row + Live Astryx ProgressBar */}
                  <div className="flex flex-col gap-3 pt-1 sm:flex-row sm:items-center sm:justify-between">
                    <HStack align="center" gap={3} wrap="wrap">
                      <Button
                        variant="primary"
                        label={isScanRunning ? "Scanning Shorts..." : "Run Shorts Discovery"}
                        icon={<ScanLine size={15} />}
                        isLoading={isScanRunning}
                        isDisabled={isScanRunning || !channelId}
                        onClick={() => void startDiscoveryScan()}
                      />
                      <Text type="supporting" color="secondary">
                        Non-blocking · Tier-1 US/EN locale · strict 9:16 + anti-spam
                      </Text>
                    </HStack>

                    {activeJob && (
                      <div className="min-w-[260px] max-w-md flex-1">
                        <VStack gap={1}>
                          <HStack justify="between" align="center" gap={2}>
                            <Text type="supporting" maxLines={1}>
                              {activeJob.status === "completed" || activeJob.status === "failed"
                                ? activeJob.message || activeJob.label
                                : activeJob.total_candidates > 0
                                  ? `${activeJob.stage} · ${activeJob.checked}/${activeJob.total_candidates} checked · ${activeJob.matched} matched`
                                  : activeJob.stage || `Scanning ${activeJob.label}...`}
                            </Text>
                            <Text type="supporting" color="secondary" hasTabularNumbers>
                              {activeJob.status === "completed"
                                ? `${activeJob.created} saved`
                                : activeJob.status === "failed"
                                  ? "failed"
                                  : `${progressPct}%`}
                            </Text>
                          </HStack>
                          <ProgressBar
                            label="Shorts discovery scan progress"
                            isLabelHidden
                            value={progressPct}
                            max={100}
                            variant={
                              activeJob.status === "failed"
                                ? "error"
                                : activeJob.status === "completed"
                                  ? "success"
                                  : "accent"
                            }
                          />
                        </VStack>
                      </div>
                    )}
                  </div>
                </VStack>
              )}
            </VStack>
          </Panel>

          {/* Leads Table Panel */}
          <Panel>
            <PanelHeader
              title={`Leads (${leads.length})`}
              right={
                <HStack wrap="wrap" align="center" gap={2}>
                  <CheckboxInput
                    size="sm"
                    label="Shorts only"
                    value={tableShortsOnly}
                    onChange={(next) => {
                      setTableShortsOnly(next);
                      void refresh({ onlyShorts: next });
                    }}
                  />

                  <Select
                    aria-label="Sort leads"
                    value={tableSortBy}
                    onChange={(e) => {
                      const next = e.target.value as LeadSortBy;
                      setTableSortBy(next);
                      void refresh({ sortBy: next });
                    }}
                    className="h-8 w-36 shrink-0 text-[12px]"
                  >
                    <option value="clip_score">Perfect Score</option>
                    <option value="velocity">Velocity /d</option>
                    <option value="outlier_ratio">Ratio (x)</option>
                    <option value="views">Views</option>
                    <option value="newest">Newest</option>
                  </Select>

                  <Select
                    aria-label="Filter status"
                    value={statusFilter}
                    onChange={(e) => {
                      const next = e.target.value;
                      setStatusFilter(next);
                      void refresh({ status: next });
                    }}
                    className="h-8 w-32 shrink-0 text-[12px]"
                  >
                    <option value="">All statuses</option>
                    <option value="new">New</option>
                    <option value="saved">Saved</option>
                    <option value="promoted">Promoted</option>
                    <option value="dismissed">Dismissed</option>
                  </Select>

                  <Button
                    size="sm"
                    variant="secondary"
                    label="Clean Old / 16:9"
                    icon={<Filter size={13} />}
                    tooltip="Dismiss any legacy leads older than 90 days or non-9:16 horizontal videos"
                    isDisabled={busy || leads.length === 0}
                    onClick={dismissOldAndNonShorts}
                  />

                  {newLeadCount > 0 && (
                    <Button
                      size="sm"
                      variant="secondary"
                      label={`Dismiss New (${newLeadCount})`}
                      isDisabled={busy}
                      onClick={dismissVisibleNew}
                    />
                  )}

                  {dismissedLeadCount > 0 && (
                    <Button
                      size="sm"
                      variant="destructive"
                      label={`Purge (${dismissedLeadCount})`}
                      icon={<Trash2 size={13} />}
                      isDisabled={busy}
                      onClick={purgeDismissed}
                    />
                  )}
                </HStack>
              }
            />

            {leads.length === 0 ? (
              <EmptyState
                title="No matching leads yet"
                description="Choose hashtags or a search query above and run Shorts Discovery to populate verified 9:16 outliers."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1120px] table-fixed border-collapse text-left">
                  <colgroup>
                    <col className="w-[26%]" />
                    <col className="w-[11%]" />
                    <col className="w-[7%]" />
                    <col className="w-[8%]" />
                    <col className="w-[6%]" />
                    <col className="w-[6%]" />
                    <col className="w-[6%]" />
                    <col className="w-[5%]" />
                    <col className="w-[7%]" />
                    <col className="w-[18%]" />
                  </colgroup>
                  <thead>
                    <tr className="border-b border-hairline bg-subtle text-[12px] font-medium text-secondary">
                      <th className="px-4 py-2.5">Lead</th>
                      <th className="px-3 py-2.5">Creator</th>
                      <th className="px-2.5 py-2.5 text-right">Views</th>
                      <th className="px-2.5 py-2.5 text-right">Velocity</th>
                      <th className="px-2.5 py-2.5 text-right">Ratio</th>
                      <th className="px-2.5 py-2.5 text-right">Score</th>
                      <th className="px-2.5 py-2.5 text-right">Age</th>
                      <th className="px-2.5 py-2.5 text-right">Len</th>
                      <th className="px-2.5 py-2.5">Status</th>
                      <th className="px-3 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leads.map((lead) => {
                      const safeUrl = isSafeHttpUrl(lead.source_url);
                      const safeThumb = isSafeHttpUrl(lead.thumbnail_url);
                      const tags = Array.isArray(lead.hashtags) ? lead.hashtags.slice(0, 3) : [];
                      const isSelected = selected?.id === lead.id;
                      return (
                        <tr
                          key={lead.id}
                          className={`border-b border-hairline text-[13px] transition-colors hover:bg-hover/60 ${
                            isSelected ? "bg-subtle" : ""
                          }`}
                        >
                          {/* LEAD: Thumbnail + clamped title + clean inline metadata */}
                          <td className="px-4 py-2.5 align-middle">
                            <div className="flex items-start gap-2.5">
                              <div
                                onMouseEnter={() => {
                                  if (safeThumb) setHoveredThumb(lead);
                                }}
                                onMouseLeave={() => {
                                  setHoveredThumb((prev) => (prev?.id === lead.id ? null : prev));
                                }}
                                onFocus={() => {
                                  if (safeThumb) setHoveredThumb(lead);
                                }}
                                onBlur={() => {
                                  setHoveredThumb((prev) => (prev?.id === lead.id ? null : prev));
                                }}
                                tabIndex={safeThumb ? 0 : undefined}
                                aria-label={
                                  safeThumb ? `Preview thumbnail for ${lead.source_title}` : undefined
                                }
                                className={`relative h-12 w-7 shrink-0 overflow-hidden rounded-inner border border-hairline bg-subtle transition-all ${
                                  safeThumb
                                    ? "cursor-zoom-in hover:border-strong hover:ring-2 hover:ring-accent/30 focus-visible:border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
                                    : ""
                                }`}
                              >
                                {safeThumb ? (
                                  // eslint-disable-next-line @next/next/no-img-element
                                  <img
                                    src={lead.thumbnail_url}
                                    alt={lead.source_title}
                                    loading="lazy"
                                    referrerPolicy="no-referrer"
                                    className="h-full w-full object-cover"
                                  />
                                ) : (
                                  <div className="flex h-full w-full items-center justify-center font-mono text-[9px] text-secondary">
                                    9:16
                                  </div>
                                )}
                              </div>

                              <div className="min-w-0 flex-1">
                                <button
                                  type="button"
                                  title={lead.source_title}
                                  onClick={() => {
                                    setSelected(lead);
                                    setNotes(lead.transcript_or_notes);
                                    setHook(lead.hook_breakdown);
                                  }}
                                  className="w-full break-words text-left font-medium leading-snug text-ink line-clamp-2 hover:text-signal"
                                >
                                  {lead.source_title}
                                </button>

                                <div className="mt-1 flex items-center gap-1.5 overflow-hidden font-mono text-[11px] text-secondary">
                                  {safeUrl && (
                                    <Link
                                      href={lead.source_url}
                                      isExternalLink
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      type="supporting"
                                    >
                                      <span className="inline-flex shrink-0 items-center gap-0.5">
                                        source <ArrowUpRight size={11} />
                                      </span>
                                    </Link>
                                  )}
                                  <span className="shrink-0 text-hairline">·</span>
                                  <span
                                    className={`shrink-0 ${lead.is_short ? "text-ok" : "text-warn"}`}
                                    title={
                                      lead.width && lead.height
                                        ? `${lead.width}x${lead.height}`
                                        : lead.is_short
                                          ? "YouTube Short"
                                          : "Non-Short / Unknown"
                                    }
                                  >
                                    {lead.is_short ? "9:16" : "16:9"}
                                  </span>
                                  {tags.length > 0 && (
                                    <span className="truncate text-secondary">
                                      · {tags.map((t) => `#${t}`).join(" · ")}
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>
                          </td>

                          {/* CREATOR */}
                          <td className="px-3 py-2.5 align-middle">
                            <span
                              title={lead.creator_name || undefined}
                              className="block truncate text-secondary"
                            >
                              {lead.creator_name || "--"}
                            </span>
                          </td>

                          {/* VIEWS */}
                          <td
                            className="px-2.5 py-2.5 text-right align-middle"
                            title={formatNumber(lead.views)}
                          >
                            <Num>{formatCompactNumber(lead.views)}</Num>
                          </td>

                          {/* VELOCITY */}
                          <td className="px-2.5 py-2.5 text-right align-middle">
                            <Num className="text-ink">{formatVelocity(lead.views_per_day)}</Num>
                          </td>

                          {/* RATIO */}
                          <td className="px-2.5 py-2.5 text-right align-middle">
                            <Num className="text-signal">{lead.outlier_ratio.toFixed(1)}x</Num>
                          </td>

                          {/* SCORE */}
                          <td
                            className="px-2.5 py-2.5 text-right align-middle"
                            title={
                              lead.clip_score_reasons?.length
                                ? lead.clip_score_reasons.join(" · ")
                                : "Perfect Clip Score (0-100)"
                            }
                          >
                            {lead.clip_score > 0 ? (
                              <Badge tone={getClipScoreTone(lead.clip_score)}>
                                {Math.round(lead.clip_score)}
                              </Badge>
                            ) : (
                              <Num className="text-secondary">--</Num>
                            )}
                          </td>

                          {/* AGE */}
                          <td
                            className="px-2.5 py-2.5 text-right align-middle text-secondary"
                            title={lead.upload_date || undefined}
                          >
                            <Num>{formatRelativeAge(lead.upload_date)}</Num>
                          </td>

                          {/* LEN */}
                          <td className="px-2.5 py-2.5 text-right align-middle text-secondary">
                            <Num>{lead.duration_sec}s</Num>
                          </td>

                          {/* STATUS */}
                          <td className="px-2.5 py-2.5 align-middle">
                            <Badge
                              tone={
                                lead.status === "promoted"
                                  ? "ok"
                                  : lead.status === "dismissed"
                                    ? "danger"
                                    : lead.status === "saved"
                                      ? "signal"
                                      : "neutral"
                              }
                            >
                              {lead.status}
                            </Badge>
                          </td>

                          {/* ACTIONS */}
                          <td className="px-3 py-2.5 text-right align-middle">
                            <HStack justify="end" align="center" gap={1}>
                              <Button
                                size="sm"
                                variant="primary"
                                label="Promote"
                                isDisabled={busy || lead.status === "promoted"}
                                onClick={() => void promote(lead)}
                              />
                              <Button
                                size="sm"
                                variant="secondary"
                                label={lead.status === "saved" ? "Unsave" : "Save"}
                                isDisabled={busy}
                                onClick={() =>
                                  void setLeadStatus(lead, lead.status === "saved" ? "new" : "saved")
                                }
                              />
                              <Button
                                size="sm"
                                variant="destructive"
                                label="Dismiss"
                                isDisabled={busy || lead.status === "dismissed"}
                                onClick={() => void setLeadStatus(lead, "dismissed")}
                              />
                            </HStack>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {/* Concept Notes & Hook Breakdown Panel */}
          {selected && (
            <Panel>
              <PanelHeader
                title={`Concept · ${selected.source_title}`}
                right={
                  <Button
                    size="sm"
                    variant="secondary"
                    label="Close"
                    onClick={() => setSelected(null)}
                  />
                }
              />
              <VStack gap={3} padding={4}>
                <Field label="Notes / Transcript">
                  <Textarea
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="h-24 font-mono text-[12px]"
                    placeholder="Key quotes, timestamps, or clip angle..."
                  />
                </Field>
                <Field label="Hook Breakdown">
                  <Textarea
                    value={hook}
                    onChange={(e) => setHook(e.target.value)}
                    className="h-16 font-mono text-[12px]"
                    placeholder="0-2s visual/spoken hook structure..."
                  />
                </Field>
                <HStack justify="end">
                  <Button
                    size="sm"
                    variant="primary"
                    label="Save notes"
                    icon={<Save size={13} />}
                    isDisabled={busy}
                    onClick={saveNotes}
                  />
                </HStack>
              </VStack>
            </Panel>
          )}

          {/* Full-Size Thumbnail Hover Preview Modal */}
          {hoveredThumb && isSafeHttpUrl(hoveredThumb.thumbnail_url) && (
            <div
              role="dialog"
              aria-label={`Thumbnail preview for ${hoveredThumb.source_title}`}
              className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6 backdrop-blur-[2px]"
            >
              <Card
                padding={0}
                elevation="high"
                className="flex max-h-[90vh] max-w-[90vw] flex-col overflow-hidden"
              >
                <div className="flex items-center justify-center bg-canvas p-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={hoveredThumb.thumbnail_url}
                    alt={hoveredThumb.source_title}
                    referrerPolicy="no-referrer"
                    className="max-h-[74vh] max-w-[84vw] rounded-inner object-contain"
                  />
                </div>
                <Divider />
                <HStack
                  justify="between"
                  align="center"
                  wrap="wrap"
                  gap={3}
                  paddingInline={4}
                  paddingBlock={3}
                >
                  <div className="min-w-0 flex-1">
                    <Text type="label" maxLines={1}>
                      {hoveredThumb.source_title}
                    </Text>
                    <Text type="supporting" color="secondary" maxLines={1}>
                      {hoveredThumb.creator_name || "Unknown creator"}
                      {hoveredThumb.width > 0 && hoveredThumb.height > 0
                        ? ` · ${hoveredThumb.width}×${hoveredThumb.height}`
                        : ""}
                    </Text>
                  </div>
                  <HStack gap={3} align="center" className="shrink-0 font-mono text-[12px]">
                    <Num className="text-ink">{formatCompactNumber(hoveredThumb.views)} views</Num>
                    <Num className="text-secondary">
                      {formatVelocity(hoveredThumb.views_per_day)}
                    </Num>
                    <Num className="text-signal">{hoveredThumb.outlier_ratio.toFixed(1)}x</Num>
                    {hoveredThumb.clip_score > 0 && (
                      <Badge tone={getClipScoreTone(hoveredThumb.clip_score)}>
                        {Math.round(hoveredThumb.clip_score)}/100
                      </Badge>
                    )}
                    <span className={hoveredThumb.is_short ? "text-ok" : "text-warn"}>
                      {hoveredThumb.is_short ? "9:16" : "16:9"}
                    </span>
                  </HStack>
                </HStack>
              </Card>
            </div>
          )}
        </VStack>
      )}
    </>
  );
}
