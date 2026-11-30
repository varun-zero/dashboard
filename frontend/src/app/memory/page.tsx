"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Check,
  CheckCircle2,
  Clipboard,
  Layers,
  Plus,
  Search,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Divider } from "@astryxdesign/core/Divider";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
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
  Stat,
  Textarea,
  formatNumber,
  formatTime,
} from "@/components/ui";
import type {
  Channel,
  ChannelLesson,
  ContentMapEntry,
  ContentMapStatus,
  HookBankEntry,
  HookFormatType,
  MemorySummary,
  RecommendedEngine,
} from "@/types";

type MemoryTab = "hooks" | "content_map" | "lessons";

const HOOK_FORMATS: HookFormatType[] = [
  "talking_head",
  "debate",
  "explainer",
  "list",
  "story",
  "demo",
];

const TOPIC_STATUSES: Array<{ value: ContentMapStatus; label: string }> = [
  { value: "worked_for_others", label: "Worked for others" },
  { value: "in_progress", label: "In progress" },
  { value: "made_by_you", label: "Made by you" },
  { value: "skip", label: "Skip" },
];

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export default function MemoryPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [channelId, setChannelId] = useState<number | null>(null);
  const [tab, setTab] = useState<MemoryTab>("hooks");
  const [summary, setSummary] = useState<MemorySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Hook Bank filters
  const [hookSearch, setHookSearch] = useState("");
  const [hookFormat, setHookFormat] = useState("");
  const [ownHitsOnly, setOwnHitsOnly] = useState(false);

  // Content Map filter
  const [topicStatusFilter, setTopicStatusFilter] = useState<string>("all");

  // Add Hook modal
  const [hookModalOpen, setHookModalOpen] = useState(false);
  const [newHookSpoken, setNewHookSpoken] = useState("");
  const [newHookOnScreen, setNewHookOnScreen] = useState("");
  const [newHookShape, setNewHookShape] = useState("");
  const [newHookFormat, setNewHookFormat] = useState<HookFormatType>("talking_head");
  const [newHookUrl, setNewHookUrl] = useState("");
  const [newHookRatio, setNewHookRatio] = useState("2.5");
  const [newHookViews, setNewHookViews] = useState("50000");
  const [newHookOwnHit, setNewHookOwnHit] = useState(false);
  const [savingHook, setSavingHook] = useState(false);

  // Add Topic modal
  const [topicModalOpen, setTopicModalOpen] = useState(false);
  const [newTopicTheme, setNewTopicTheme] = useState("");
  const [newTopicTitle, setNewTopicTitle] = useState("");
  const [newTopicStatus, setNewTopicStatus] = useState<ContentMapStatus>("worked_for_others");
  const [newTopicShape, setNewTopicShape] = useState("");
  const [newTopicEngine, setNewTopicEngine] = useState<RecommendedEngine>("remotion");
  const [newTopicNotes, setNewTopicNotes] = useState("");
  const [savingTopic, setSavingTopic] = useState(false);

  // Draft Lesson modal
  const [lessonModalOpen, setLessonModalOpen] = useState(false);
  const [newLessonText, setNewLessonText] = useState("");
  const [newLessonEvidence, setNewLessonEvidence] = useState("");
  const [savingLesson, setSavingLesson] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<Channel[]>("/api/channels")
      .then((list) => {
        if (!active) return;
        setChannels(list);
        if (list.length > 0) {
          setChannelId((prev) => prev ?? list[0].id);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : String(err));
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const loadSummary = useCallback(async () => {
    if (channelId == null) return;
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (hookSearch.trim()) qs.set("search", hookSearch.trim());
      if (hookFormat) qs.set("format_type", hookFormat);
      if (ownHitsOnly) qs.set("own_hits_only", "true");
      if (topicStatusFilter && topicStatusFilter !== "all") {
        qs.set("topic_status", topicStatusFilter);
      }
      const query = qs.toString() ? `?${qs.toString()}` : "";
      const data = await apiFetch<MemorySummary>(`/api/memory/${channelId}/summary${query}`);
      setSummary(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [channelId, hookSearch, hookFormat, ownHitsOnly, topicStatusFilter]);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  const activeChannel = channels.find((c) => c.id === channelId) ?? null;

  const handleCopy = async (id: string, text: string) => {
    const ok = await copyToClipboard(text);
    if (ok) {
      setCopiedId(id);
      window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1600);
    }
  };

  const handleCreateHook = async () => {
    if (channelId == null) return;
    if (!newHookSpoken.trim() && !newHookOnScreen.trim()) {
      setError("Enter either the verbatim first spoken line or an on-screen hook.");
      return;
    }
    setSavingHook(true);
    setError(null);
    try {
      await apiFetch<HookBankEntry>("/api/memory/hooks", {
        method: "POST",
        body: JSON.stringify({
          channel_id: channelId,
          source_url: newHookUrl.trim(),
          first_spoken_line: newHookSpoken,
          on_screen_hook: newHookOnScreen.trim(),
          hook_shape: newHookShape.trim(),
          format_type: newHookFormat,
          views: Math.max(0, Number(newHookViews) || 0),
          outlier_ratio: Math.max(0, Number(newHookRatio) || 0),
          is_own_hit: newHookOwnHit,
        }),
      });
      setHookModalOpen(false);
      setNewHookSpoken("");
      setNewHookOnScreen("");
      setNewHookShape("");
      setNewHookUrl("");
      setNewHookOwnHit(false);
      setNotice("Hook logged verbatim into Hook Bank.");
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingHook(false);
    }
  };

  const handleDeleteHook = async (hookId: number) => {
    try {
      await apiFetch(`/api/memory/hooks/${hookId}`, { method: "DELETE" });
      setNotice("Hook removed from Hook Bank.");
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleCreateTopic = async () => {
    if (channelId == null || !newTopicTitle.trim()) return;
    setSavingTopic(true);
    setError(null);
    try {
      await apiFetch<ContentMapEntry>("/api/memory/topics", {
        method: "POST",
        body: JSON.stringify({
          channel_id: channelId,
          theme: newTopicTheme.trim() || activeChannel?.niche_category || "General",
          topic: newTopicTitle.trim(),
          status: newTopicStatus,
          best_hook_shape: newTopicShape.trim(),
          recommended_engine: newTopicEngine,
          notes: newTopicNotes.trim(),
        }),
      });
      setTopicModalOpen(false);
      setNewTopicTitle("");
      setNewTopicShape("");
      setNewTopicNotes("");
      setNotice("Topic saved to Content Map.");
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingTopic(false);
    }
  };

  const handleTopicStatusChange = async (topicId: number, status: ContentMapStatus) => {
    try {
      await apiFetch<ContentMapEntry>(`/api/memory/topics/${topicId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleCreateLesson = async () => {
    if (channelId == null || newLessonText.trim().length < 6) return;
    setSavingLesson(true);
    setError(null);
    const evidenceIds = newLessonEvidence
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n > 0);
    try {
      await apiFetch<ChannelLesson>("/api/memory/lessons", {
        method: "POST",
        body: JSON.stringify({
          channel_id: channelId,
          lesson_text: newLessonText.trim(),
          evidence_clip_ids: evidenceIds,
        }),
      });
      setLessonModalOpen(false);
      setNewLessonText("");
      setNewLessonEvidence("");
      setNotice("Lesson saved to Pending Approval. Approve it to activate in Gemini Check Packets.");
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingLesson(false);
    }
  };

  const handleLessonDecision = async (lessonId: number, action: "approve" | "reject") => {
    try {
      await apiFetch<ChannelLesson>(`/api/memory/lessons/${lessonId}/${action}`, {
        method: "POST",
      });
      setNotice(
        action === "approve"
          ? "Lesson approved and activated for future Gemini Check Packets."
          : "Lesson rejected and excluded from Gemini Check Packets."
      );
      await loadSummary();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const totalTopics = summary
    ? Object.values(summary.content_map_status_counts).reduce((a, b) => a + b, 0)
    : 0;

  return (
    <>
      <PageHeader
        title="Memory & Lessons"
        subtitle="Three-document per-channel memory loop: Hook Bank, Content Map, and human-approved Lessons."
        right={
          <HStack gap={2} align="center" wrap="wrap">
            <Text type="supporting" color="secondary" className="hidden sm:inline">
              Channel
            </Text>
            <Select
              aria-label="Active memory channel"
              value={channelId ?? ""}
              onChange={(e) => {
                setChannelId(Number(e.target.value));
                setNotice(null);
              }}
              className="h-9 w-48"
            >
              {channels.map((ch) => (
                <option key={ch.id} value={ch.id}>
                  {ch.name}
                </option>
              ))}
            </Select>
          </HStack>
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <NoticeBanner message={notice} onDismiss={() => setNotice(null)} />

      {channels.length === 0 && !loading ? (
        <Panel>
          <EmptyState
            title="No channels configured"
            description="Create or seed your CutsFM channels first to build channel memory."
          />
        </Panel>
      ) : (
        <VStack gap={5}>
          {/* KPI Strip */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat
              label="Logged Hooks"
              value={summary ? formatNumber(summary.hook_bank_total) : "--"}
            />
            <Stat
              label="Mapped Topics"
              value={summary ? formatNumber(totalTopics) : "--"}
            />
            <Stat
              label="Pending Approval"
              value={summary ? summary.lessons_pending.length : "--"}
            />
            <Stat
              label="Active Rules"
              value={summary ? summary.lessons_approved.length : "--"}
            />
          </div>

          {/* 3-Tab Memory Workspace */}
          <Panel>
            <div className="px-5 pt-3">
              <TabList
                aria-label="Channel memory documents"
                size="sm"
                hasDivider
                value={tab}
                onChange={(next) => setTab(next as MemoryTab)}
              >
                <Tab value="hooks" label="Hook Bank" icon={<Sparkles size={14} />} />
                <Tab value="content_map" label="Content Map" icon={<Layers size={14} />} />
                <Tab
                  value="lessons"
                  label={`Lessons Log${summary && summary.lessons_pending.length > 0 ? ` (${summary.lessons_pending.length})` : ""}`}
                  icon={<BookOpen size={14} />}
                />
              </TabList>
            </div>

            {loading && !summary ? (
              <LoadingState label="Loading channel memory..." />
            ) : (
              <div className="p-5">
                {/* ================= TAB 1: HOOK BANK ================= */}
                {tab === "hooks" && summary && (
                  <VStack gap={5}>
                    {/* Top 3 Recurring Patterns ("Patterns So Far") */}
                    <VStack gap={3}>
                      <HStack justify="between" align="center" wrap="wrap" gap={2}>
                        <VStack gap={0}>
                          <Heading level={4}>Patterns So Far</Heading>
                          <Text type="supporting" color="secondary">
                            Top 3 recurring hook shapes automatically injected into Gemini Check Packets.
                          </Text>
                        </VStack>
                        <Button
                          size="sm"
                          variant="primary"
                          label="Add Hook"
                          icon={<Plus size={14} />}
                          onClick={() => setHookModalOpen(true)}
                        />
                      </HStack>

                      {summary.top_hook_shapes.length > 0 ? (
                        <div className="grid gap-3 md:grid-cols-3">
                          {summary.top_hook_shapes.map((pattern) => (
                            <Card key={pattern.hook_shape} variant="muted" padding={4} elevation="none">
                              <VStack gap={2}>
                                <HStack justify="between" align="center" gap={2}>
                                  <Badge tone="signal">{`${pattern.count}x logged`}</Badge>
                                  <Text type="supporting" color="secondary" hasTabularNumbers>
                                    avg {pattern.avg_outlier_ratio.toFixed(1)}x
                                  </Text>
                                </HStack>
                                <Text type="label" weight="semibold">
                                  {pattern.hook_shape}
                                </Text>
                                {(pattern.example_first_spoken_line || pattern.example_on_screen_hook) && (
                                  <Text type="supporting" color="secondary" className="italic">
                                    &ldquo;
                                    {pattern.example_first_spoken_line ||
                                      pattern.example_on_screen_hook}
                                    &rdquo;
                                  </Text>
                                )}
                              </VStack>
                            </Card>
                          ))}
                        </div>
                      ) : (
                        <Card variant="muted" padding={4} elevation="none">
                          <Text type="supporting" color="secondary">
                            No recurring hook shapes tagged yet. Promote outlier leads or add hooks with a structural{" "}
                            <span className="font-mono">hook_shape</span> (e.g. &ldquo;benchmark shock + hardware constraint&rdquo;) to unlock automatic pattern summaries.
                          </Text>
                        </Card>
                      )}
                    </VStack>

                    <Divider />

                    {/* Filter Toolbar */}
                    <HStack justify="between" align="center" wrap="wrap" gap={3}>
                      <HStack gap={2} align="center" wrap="wrap" className="flex-1">
                        <div className="relative flex min-w-[220px] flex-1 max-w-md items-center">
                          <Search
                            size={14}
                            className="pointer-events-none absolute left-3 text-secondary"
                          />
                          <Input
                            value={hookSearch}
                            onChange={(e) => setHookSearch(e.target.value)}
                            placeholder="Search verbatim spoken line, on-screen hook, or shape..."
                            className="pl-9"
                          />
                        </div>
                        <Select
                          aria-label="Filter by format"
                          value={hookFormat}
                          onChange={(e) => setHookFormat(e.target.value)}
                          className="w-40"
                        >
                          <option value="">All formats</option>
                          {HOOK_FORMATS.map((f) => (
                            <option key={f} value={f}>
                              {f.replace("_", " ")}
                            </option>
                          ))}
                        </Select>
                        <CheckboxInput
                          size="sm"
                          label="Own hits only"
                          value={ownHitsOnly}
                          onChange={(checked) => setOwnHitsOnly(checked)}
                        />
                      </HStack>
                      <Text type="supporting" color="secondary" hasTabularNumbers>
                        {summary.hook_bank.length} of {summary.hook_bank_total} hooks
                      </Text>
                    </HStack>

                    {/* Hook Bank Table */}
                    {summary.hook_bank.length > 0 ? (
                      <div className="overflow-x-auto rounded-element border border-hairline">
                        <table className="w-full border-collapse text-left text-[13px]">
                          <thead className="border-b border-hairline bg-subtle text-[11px] uppercase tracking-wider text-secondary">
                            <tr>
                              <th className="px-4 py-2.5 font-medium">Verbatim Opening / On-Screen Hook</th>
                              <th className="px-4 py-2.5 font-medium">Hook Shape</th>
                              <th className="px-4 py-2.5 font-medium">Format</th>
                              <th className="px-4 py-2.5 font-medium text-right">Performance</th>
                              <th className="px-4 py-2.5 font-medium text-right">Actions</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-hairline">
                            {summary.hook_bank.map((hook) => {
                              const copyTarget =
                                hook.first_spoken_line || hook.on_screen_hook || hook.hook_shape;
                              const copyKey = `hook-${hook.id}`;
                              return (
                                <tr key={hook.id} className="hover:bg-subtle/60">
                                  <td className="max-w-md px-4 py-3 align-top">
                                    <VStack gap={1}>
                                      {hook.first_spoken_line ? (
                                        <Text type="body" weight="medium">
                                          &ldquo;{hook.first_spoken_line}&rdquo;
                                        </Text>
                                      ) : null}
                                      {hook.on_screen_hook ? (
                                        <Text type="supporting" color="secondary">
                                          Card: {hook.on_screen_hook}
                                        </Text>
                                      ) : null}
                                      {hook.is_own_hit && (
                                        <div>
                                          <Badge tone="ok">Own Hit</Badge>
                                        </div>
                                      )}
                                    </VStack>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    {hook.hook_shape ? (
                                      <Badge tone="neutral">{hook.hook_shape}</Badge>
                                    ) : (
                                      <Text type="supporting" color="secondary">
                                        --
                                      </Text>
                                    )}
                                  </td>
                                  <td className="px-4 py-3 align-top text-secondary">
                                    {hook.format_type.replace("_", " ")}
                                  </td>
                                  <td className="px-4 py-3 align-top text-right">
                                    <VStack gap={0} align="end">
                                      <Num className="font-semibold">
                                        {hook.outlier_ratio.toFixed(1)}x
                                      </Num>
                                      <Text type="supporting" color="secondary" hasTabularNumbers>
                                        {formatNumber(hook.views)} views
                                      </Text>
                                    </VStack>
                                  </td>
                                  <td className="px-4 py-3 align-top text-right">
                                    <HStack justify="end" gap={1}>
                                      <IconButton
                                        size="sm"
                                        variant="ghost"
                                        label="Copy hook line"
                                        tooltip={copiedId === copyKey ? "Copied" : "Copy verbatim hook"}
                                        icon={
                                          copiedId === copyKey ? (
                                            <Check size={14} />
                                          ) : (
                                            <Clipboard size={14} />
                                          )
                                        }
                                        onClick={() => void handleCopy(copyKey, copyTarget)}
                                      />
                                      <IconButton
                                        size="sm"
                                        variant="ghost"
                                        label="Delete hook"
                                        tooltip="Remove hook"
                                        icon={<Trash2 size={14} />}
                                        onClick={() => void handleDeleteHook(hook.id)}
                                      />
                                    </HStack>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <EmptyState
                        title="Hook Bank is empty"
                        description="Promote winning leads from Research or add hooks manually to track verbatim opening lines and recurring hook shapes."
                        actions={
                          <Button
                            size="sm"
                            variant="primary"
                            label="Add First Hook"
                            icon={<Plus size={14} />}
                            onClick={() => setHookModalOpen(true)}
                          />
                        }
                      />
                    )}
                  </VStack>
                )}

                {/* ================= TAB 2: CONTENT MAP ================= */}
                {tab === "content_map" && summary && (
                  <VStack gap={4}>
                    <HStack justify="between" align="center" wrap="wrap" gap={3}>
                      <HStack gap={2} wrap="wrap">
                        <Button
                          size="sm"
                          variant={topicStatusFilter === "all" ? "primary" : "secondary"}
                          label={`All (${totalTopics})`}
                          onClick={() => setTopicStatusFilter("all")}
                        />
                        {TOPIC_STATUSES.map((st) => (
                          <Button
                            key={st.value}
                            size="sm"
                            variant={topicStatusFilter === st.value ? "primary" : "secondary"}
                            label={`${st.label} (${summary.content_map_status_counts[st.value] ?? 0})`}
                            onClick={() => setTopicStatusFilter(st.value)}
                          />
                        ))}
                      </HStack>
                      <Button
                        size="sm"
                        variant="primary"
                        label="Add Topic"
                        icon={<Plus size={14} />}
                        onClick={() => {
                          setNewTopicTheme(activeChannel?.niche_category || "General");
                          setNewTopicEngine(
                            activeChannel?.slug === "bytecutsfm" ? "hyperframes" : "remotion"
                          );
                          setTopicModalOpen(true);
                        }}
                      />
                    </HStack>

                    {summary.content_map_by_theme.length > 0 ? (
                      <VStack gap={4}>
                        {summary.content_map_by_theme.map((group) => (
                          <Panel key={group.theme}>
                            <PanelHeader
                              title={group.theme}
                              right={
                                <Text type="supporting" color="secondary" hasTabularNumbers>
                                  {group.topics.length} topic{group.topics.length === 1 ? "" : "s"}
                                </Text>
                              }
                            />
                            <div className="divide-y divide-hairline">
                              {group.topics.map((item) => (
                                <HStack
                                  key={item.id}
                                  justify="between"
                                  align="center"
                                  wrap="wrap"
                                  gap={3}
                                  paddingInline={4}
                                  paddingBlock={3}
                                >
                                  <VStack gap={1} className="min-w-0 flex-1">
                                    <HStack gap={2} align="center" wrap="wrap">
                                      <Text type="body" weight="medium">
                                        {item.topic}
                                      </Text>
                                      <Badge tone="neutral">{item.recommended_engine}</Badge>
                                      <Text type="supporting" color="secondary" hasTabularNumbers>
                                        {item.outlier_count} outlier{item.outlier_count === 1 ? "" : "s"}
                                      </Text>
                                    </HStack>
                                    {(item.best_hook_shape || item.notes) && (
                                      <Text type="supporting" color="secondary">
                                        {item.best_hook_shape
                                          ? `Best shape: ${item.best_hook_shape}`
                                          : ""}
                                        {item.best_hook_shape && item.notes ? " · " : ""}
                                        {item.notes}
                                      </Text>
                                    )}
                                  </VStack>

                                  <Select
                                    aria-label={`Status for ${item.topic}`}
                                    value={item.status}
                                    onChange={(e) =>
                                      void handleTopicStatusChange(
                                        item.id,
                                        e.target.value as ContentMapStatus
                                      )
                                    }
                                    className="h-8 w-44 text-[12px]"
                                  >
                                    {TOPIC_STATUSES.map((st) => (
                                      <option key={st.value} value={st.value}>
                                        {st.label}
                                      </option>
                                    ))}
                                  </Select>
                                </HStack>
                              ))}
                            </div>
                          </Panel>
                        ))}
                      </VStack>
                    ) : (
                      <EmptyState
                        title="No topics in Content Map yet"
                        description="Promoting an outlier lead automatically creates an In Progress topic here, or add niche topics manually."
                        actions={
                          <Button
                            size="sm"
                            variant="primary"
                            label="Add First Topic"
                            icon={<Plus size={14} />}
                            onClick={() => setTopicModalOpen(true)}
                          />
                        }
                      />
                    )}
                  </VStack>
                )}

                {/* ================= TAB 3: LESSONS LOG ================= */}
                {tab === "lessons" && summary && (
                  <VStack gap={5}>
                    <HStack justify="between" align="center" wrap="wrap" gap={2}>
                      <VStack gap={0}>
                        <Heading level={4}>Human-in-the-Loop Lessons Rulebook</Heading>
                        <Text type="supporting" color="secondary">
                          Only explicitly approved lessons are injected into Gemini Check Packets (top 5 active rules).
                        </Text>
                      </VStack>
                      <Button
                        size="sm"
                        variant="primary"
                        label="Draft Lesson"
                        icon={<Plus size={14} />}
                        onClick={() => setLessonModalOpen(true)}
                      />
                    </HStack>

                    {/* Pending Approval Gate */}
                    <VStack gap={3}>
                      <HStack justify="between" align="center">
                        <Text type="label" weight="semibold">
                          Pending Approval ({summary.lessons_pending.length})
                        </Text>
                        <Text type="supporting" color="secondary">
                          Never active until you click Approve
                        </Text>
                      </HStack>

                      {summary.lessons_pending.length > 0 ? (
                        <VStack gap={3}>
                          {summary.lessons_pending.map((lesson) => (
                            <Card
                              key={lesson.id}
                              variant="muted"
                              padding={4}
                              elevation="none"
                              className="border border-hairline"
                            >
                              <VStack gap={3}>
                                <HStack justify="between" align="center" wrap="wrap" gap={2}>
                                  <HStack gap={2} align="center">
                                    <Badge
                                      tone={lesson.confidence === "validated" ? "ok" : "warn"}
                                    >
                                      {lesson.confidence === "validated"
                                        ? `Validated (${lesson.evidence_count} clips)`
                                        : `Hunch (${lesson.evidence_count} clip)`}
                                    </Badge>
                                    <Badge tone="neutral">Pending Approval</Badge>
                                  </HStack>
                                  <Text type="supporting" color="secondary">
                                    Drafted {formatTime(lesson.created_at)}
                                  </Text>
                                </HStack>

                                <Text type="body" weight="medium">
                                  {lesson.lesson_text}
                                </Text>

                                <HStack justify="between" align="center" wrap="wrap" gap={2}>
                                  <Text type="supporting" color="secondary">
                                    {lesson.evidence_clip_ids.length > 0
                                      ? `Evidence clips: #${lesson.evidence_clip_ids.join(", #")}`
                                      : "Manual draft"}
                                  </Text>
                                  <HStack gap={2}>
                                    <Button
                                      size="sm"
                                      variant="secondary"
                                      label="Reject"
                                      icon={<XCircle size={14} />}
                                      onClick={() => void handleLessonDecision(lesson.id, "reject")}
                                    />
                                    <Button
                                      size="sm"
                                      variant="primary"
                                      label="Approve"
                                      icon={<CheckCircle2 size={14} />}
                                      onClick={() => void handleLessonDecision(lesson.id, "approve")}
                                    />
                                  </HStack>
                                </HStack>
                              </VStack>
                            </Card>
                          ))}
                        </VStack>
                      ) : (
                        <Banner
                          status="info"
                          title="No lessons awaiting review"
                          description="Flop post-mortems and manual lesson drafts appear here for explicit approval before entering your active Gemini rulebook."
                        />
                      )}
                    </VStack>

                    <Divider />

                    {/* Active Approved Lessons */}
                    <VStack gap={3}>
                      <HStack justify="between" align="center">
                        <Text type="label" weight="semibold">
                          Active Approved Lessons ({summary.lessons_approved.length})
                        </Text>
                        {summary.lessons_rejected_count > 0 && (
                          <Text type="supporting" color="secondary">
                            {summary.lessons_rejected_count} rejected (hidden from Gemini)
                          </Text>
                        )}
                      </HStack>

                      {summary.lessons_approved.length > 0 ? (
                        <div className="divide-y divide-hairline rounded-element border border-hairline">
                          {summary.lessons_approved.map((lesson, idx) => (
                            <VStack key={lesson.id} gap={1.5} paddingInline={4} paddingBlock={3}>
                              <HStack justify="between" align="center" wrap="wrap" gap={2}>
                                <HStack gap={2} align="center">
                                  <Badge tone="ok">
                                    {idx < 5 ? "Active in Gemini" : "Archived Rule"}
                                  </Badge>
                                  <Badge
                                    tone={lesson.confidence === "validated" ? "ok" : "warn"}
                                  >
                                    {lesson.confidence === "validated"
                                      ? `Validated (${lesson.evidence_count} clips)`
                                      : `Hunch (${lesson.evidence_count} clip)`}
                                  </Badge>
                                </HStack>
                                <Text type="supporting" color="secondary">
                                  Approved {formatTime(lesson.approved_at)}
                                </Text>
                              </HStack>
                              <Text type="body">{lesson.lesson_text}</Text>
                            </VStack>
                          ))}
                        </div>
                      ) : (
                        <EmptyState
                          title="No approved lessons yet"
                          description="Approve a drafted lesson above to automatically inject it into this channel's Gemini Check Packets."
                        />
                      )}
                    </VStack>
                  </VStack>
                )}
              </div>
            )}
          </Panel>
        </VStack>
      )}

      {/* ================= ADD HOOK DIALOG ================= */}
      <Dialog
        isOpen={hookModalOpen}
        onOpenChange={setHookModalOpen}
        width={620}
        purpose="form"
        padding={5}
      >
        <VStack gap={4}>
          <DialogHeader
            title="Log Hook to Hook Bank"
            subtitle="Store the exact verbatim opening spoken line and plain-English structural shape."
            hasDivider
            onOpenChange={setHookModalOpen}
          />
          <Field label="First Spoken Line (exact verbatim — never altered)">
            <Textarea
              value={newHookSpoken}
              onChange={(e) => setNewHookSpoken(e.target.value)}
              rows={2}
              placeholder='e.g. "This $200 GPU just beat a $4,000 server in local inference."'
            />
          </Field>
          <Field label="On-Screen Hook Card">
            <Input
              value={newHookOnScreen}
              onChange={(e) => setNewHookOnScreen(e.target.value)}
              placeholder="e.g. $200 GPU vs $4,000 Server"
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Hook Shape (plain-English structural pattern)">
              <Input
                value={newHookShape}
                onChange={(e) => setNewHookShape(e.target.value)}
                placeholder="e.g. benchmark shock + hardware constraint"
              />
            </Field>
            <Field label="Format Type">
              <Select
                value={newHookFormat}
                onChange={(e) => setNewHookFormat(e.target.value as HookFormatType)}
              >
                {HOOK_FORMATS.map((f) => (
                  <option key={f} value={f}>
                    {f.replace("_", " ")}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Views">
              <Input
                type="number"
                min={0}
                value={newHookViews}
                onChange={(e) => setNewHookViews(e.target.value)}
              />
            </Field>
            <Field label="Outlier Ratio (x)">
              <Input
                type="number"
                step="0.1"
                min={0}
                value={newHookRatio}
                onChange={(e) => setNewHookRatio(e.target.value)}
              />
            </Field>
            <Field label="Source URL">
              <Input
                value={newHookUrl}
                onChange={(e) => setNewHookUrl(e.target.value)}
                placeholder="https://youtube.com/shorts/..."
              />
            </Field>
          </div>
          <CheckboxInput
            size="sm"
            label="Mark as own channel hit"
            value={newHookOwnHit}
            onChange={(checked) => setNewHookOwnHit(checked)}
          />
          <Divider />
          <HStack justify="end" gap={2}>
            <Button size="sm" variant="secondary" label="Cancel" onClick={() => setHookModalOpen(false)} />
            <Button
              size="sm"
              variant="primary"
              label={savingHook ? "Saving..." : "Save Hook"}
              isLoading={savingHook}
              onClick={() => void handleCreateHook()}
            />
          </HStack>
        </VStack>
      </Dialog>

      {/* ================= ADD TOPIC DIALOG ================= */}
      <Dialog
        isOpen={topicModalOpen}
        onOpenChange={setTopicModalOpen}
        width={580}
        purpose="form"
        padding={5}
      >
        <VStack gap={4}>
          <DialogHeader
            title="Add Content Map Topic"
            subtitle="Map validated niche angles by theme and recommended render engine."
            hasDivider
            onOpenChange={setTopicModalOpen}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Theme">
              <Input
                value={newTopicTheme}
                onChange={(e) => setNewTopicTheme(e.target.value)}
                placeholder="e.g. Local LLMs, Founder Debates"
              />
            </Field>
            <Field label="Status">
              <Select
                value={newTopicStatus}
                onChange={(e) => setNewTopicStatus(e.target.value as ContentMapStatus)}
              >
                {TOPIC_STATUSES.map((st) => (
                  <option key={st.value} value={st.value}>
                    {st.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Field label="Topic">
            <Input
              value={newTopicTitle}
              onChange={(e) => setNewTopicTitle(e.target.value)}
              placeholder="e.g. Running Qwen 3 locally on 8GB VRAM"
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Best Hook Shape">
              <Input
                value={newTopicShape}
                onChange={(e) => setNewTopicShape(e.target.value)}
                placeholder="e.g. benchmark shock + hardware constraint"
              />
            </Field>
            <Field label="Recommended Engine">
              <Select
                value={newTopicEngine}
                onChange={(e) => setNewTopicEngine(e.target.value as RecommendedEngine)}
              >
                <option value="remotion">Remotion</option>
                <option value="hyperframes">HyperFrames</option>
              </Select>
            </Field>
          </div>
          <Field label="Notes">
            <Textarea
              value={newTopicNotes}
              onChange={(e) => setNewTopicNotes(e.target.value)}
              rows={2}
              placeholder="Angle, proof links, or retention notes..."
            />
          </Field>
          <Divider />
          <HStack justify="end" gap={2}>
            <Button size="sm" variant="secondary" label="Cancel" onClick={() => setTopicModalOpen(false)} />
            <Button
              size="sm"
              variant="primary"
              label={savingTopic ? "Saving..." : "Save Topic"}
              isLoading={savingTopic}
              isDisabled={!newTopicTitle.trim()}
              onClick={() => void handleCreateTopic()}
            />
          </HStack>
        </VStack>
      </Dialog>

      {/* ================= DRAFT LESSON DIALOG ================= */}
      <Dialog
        isOpen={lessonModalOpen}
        onOpenChange={setLessonModalOpen}
        width={580}
        purpose="form"
        padding={5}
      >
        <VStack gap={4}>
          <DialogHeader
            title="Draft Channel Lesson"
            subtitle="All drafted lessons start as Pending Approval until explicitly activated."
            hasDivider
            onOpenChange={setLessonModalOpen}
          />
          <Field label='Lesson ("When we [action], [measured outcome (numbers)]. Next: [single concrete change].")'>
            <Textarea
              value={newLessonText}
              onChange={(e) => setNewLessonText(e.target.value)}
              rows={4}
              placeholder="When we cut intros to <= 6 words with a concrete dollar figure, median views rose 2.3x. Next: cap opening hook card at 6 words."
            />
          </Field>
          <Field label="Evidence Clip IDs (comma-separated, e.g. 12, 19 — 2+ clips marks Validated)">
            <Input
              value={newLessonEvidence}
              onChange={(e) => setNewLessonEvidence(e.target.value)}
              placeholder="12, 19"
            />
          </Field>
          <Divider />
          <HStack justify="end" gap={2}>
            <Button size="sm" variant="secondary" label="Cancel" onClick={() => setLessonModalOpen(false)} />
            <Button
              size="sm"
              variant="primary"
              label={savingLesson ? "Saving..." : "Save Pending Lesson"}
              isLoading={savingLesson}
              isDisabled={newLessonText.trim().length < 6}
              onClick={() => void handleCreateLesson()}
            />
          </HStack>
        </VStack>
      </Dialog>
    </>
  );
}
