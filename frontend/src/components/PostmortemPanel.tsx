"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Check,
  Clipboard,
  FilePlus2,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Divider } from "@astryxdesign/core/Divider";
import { HStack } from "@astryxdesign/core/HStack";
import { Link } from "@astryxdesign/core/Link";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { apiFetch } from "@/lib/api";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Field,
  LoadingState,
  NoticeBanner,
  Num,
  Panel,
  PanelHeader,
  Select,
  Textarea,
  formatNumber,
  formatTime,
} from "@/components/ui";
import type {
  Channel,
  ChannelLesson,
  PostmortemClipResult,
  PostmortemOverview,
  PostmortemRunResult,
} from "@/types";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export default function PostmortemPanel({ channels }: { channels: Channel[] }) {
  const [channelId, setChannelId] = useState<number | null>(
    channels.length > 0 ? channels[0].id : null
  );
  const [data, setData] = useState<PostmortemOverview | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Save Pending Lesson dialog state
  const [lessonClip, setLessonClip] = useState<PostmortemClipResult | null>(null);
  const [lessonText, setLessonText] = useState("");
  const [savingLesson, setSavingLesson] = useState(false);

  useEffect(() => {
    if (channelId == null && channels.length > 0) {
      setChannelId(channels[0].id);
    }
  }, [channels, channelId]);

  const load = useCallback(async (cid: number) => {
    setLoading(true);
    try {
      const res = await apiFetch<PostmortemOverview>(`/api/analytics/${cid}/postmortem`);
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (channelId != null) {
      void load(channelId);
    }
  }, [channelId, load]);

  const handleRunCheck = async () => {
    if (channelId == null) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<PostmortemRunResult>(
        `/api/analytics/${channelId}/run-postmortem`,
        { method: "POST", body: JSON.stringify({}) }
      );
      if (res.evaluated_count === 0) {
        setNotice("No new mature (>= 72h) pending clips to evaluate for this channel.");
      } else {
        setNotice(
          `Day-3 check evaluated ${res.evaluated_count} clip(s): ${res.hits_count} hit(s), ${res.flops_count} flop(s), ${res.neutrals_count} normal.`
        );
      }
      await load(channelId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  };

  const handleCopy = async (key: string, content: string) => {
    const ok = await copyText(content);
    if (ok) {
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((curr) => (curr === key ? null : curr)), 1800);
    }
  };

  const openLessonModal = (clip: PostmortemClipResult) => {
    setLessonClip(clip);
    setLessonText(
      clip.suggested_lesson_text ||
        `When we published "${clip.title}", clip hit ${clip.times_normal.toFixed(2)}x median (${formatNumber(clip.views)} views). Next: tighten the opening 2.5s hook.`
    );
  };

  const savePendingLesson = async () => {
    if (!lessonClip || channelId == null || !lessonText.trim()) return;
    setSavingLesson(true);
    setError(null);
    try {
      await apiFetch<ChannelLesson>("/api/memory/lessons", {
        method: "POST",
        body: JSON.stringify({
          channel_id: channelId,
          lesson_text: lessonText.trim(),
          evidence_clip_ids: [lessonClip.clip_id],
        }),
      });
      setNotice("Saved as Pending Approval in Memory & Lessons. Review and approve before it enters your Gemini Check Packet.");
      setLessonClip(null);
      setLessonText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingLesson(false);
    }
  };

  if (channels.length === 0) return null;

  const baseline = data?.baseline;
  const readyCount = data?.ready_for_review.length ?? 0;

  return (
    <>
      <Panel>
        <PanelHeader
          title="Day-3 Hit-or-Flop Post-Mortem"
          subtitle="30-clip median baseline (excluding < 72h clips). Auto-logs hits to Hook Bank; lessons stay pending until approved."
          right={
            <HStack gap={2} align="center" wrap="wrap">
              <Select
                aria-label="Post-mortem channel"
                value={channelId ?? ""}
                onChange={(e) => {
                  setChannelId(Number(e.target.value));
                  setNotice(null);
                }}
                className="h-8 w-44 text-[12px]"
              >
                {channels.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
              <Button
                size="sm"
                variant="primary"
                label={running ? "Checking..." : "Run Day-3 Check"}
                icon={<RefreshCw size={14} />}
                isLoading={running}
                isDisabled={running || channelId == null}
                onClick={() => void handleRunCheck()}
              />
            </HStack>
          }
        />

        <VStack gap={4} padding={5}>
          <ErrorBanner message={error} onDismiss={() => setError(null)} />
          <NoticeBanner message={notice} onDismiss={() => setNotice(null)} />

          {loading && !data ? (
            <LoadingState label="Computing 30-clip median baseline..." />
          ) : (
            <>
              {/* Median Baseline Row */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Card variant="muted" padding={3} elevation="none">
                  <VStack gap={1}>
                    <Text type="supporting" color="secondary">
                      Median Views (30-clip)
                    </Text>
                    <Text size="xl" weight="semibold" hasTabularNumbers>
                      {baseline ? formatNumber(Math.round(baseline.median_views)) : "--"}
                    </Text>
                  </VStack>
                </Card>

                <Card variant="muted" padding={3} elevation="none">
                  <VStack gap={1}>
                    <Text type="supporting" color="secondary">
                      Median APV
                    </Text>
                    <Text size="xl" weight="semibold" hasTabularNumbers>
                      {baseline ? `${baseline.median_apv_pct.toFixed(1)}%` : "--"}
                    </Text>
                  </VStack>
                </Card>

                <Card variant="muted" padding={3} elevation="none">
                  <VStack gap={1}>
                    <Text type="supporting" color="secondary">
                      Median Shares / 1k
                    </Text>
                    <Text size="xl" weight="semibold" hasTabularNumbers>
                      {baseline ? baseline.median_shares_per_1k.toFixed(2) : "--"}
                    </Text>
                  </VStack>
                </Card>

                <Card variant="muted" padding={3} elevation="none">
                  <VStack gap={1}>
                    <HStack justify="between" align="center">
                      <Text type="supporting" color="secondary">
                        Mature Sample
                      </Text>
                      {baseline?.building_baseline ? (
                        <Badge tone="warn">Building baseline</Badge>
                      ) : (
                        <Badge tone="ok">Active</Badge>
                      )}
                    </HStack>
                    <Text size="xl" weight="semibold" hasTabularNumbers>
                      {baseline ? `${baseline.sample_size} / 30` : "--"}
                    </Text>
                  </VStack>
                </Card>
              </div>

              {/* Ready for Day-3 Review */}
              {readyCount > 0 && (
                <VStack gap={2}>
                  <HStack justify="between" align="center">
                    <HStack gap={2} align="center">
                      <Activity size={14} className="text-accent" />
                      <Text type="label" weight="semibold">
                        Ready for Day-3 Review ({readyCount})
                      </Text>
                    </HStack>
                    <Text type="supporting" color="secondary">
                      Published &gt;= 72h ago
                    </Text>
                  </HStack>
                  <div className="divide-y divide-hairline rounded-element border border-hairline">
                    {data?.ready_for_review.map((clip) => (
                      <HStack
                        key={clip.clip_id}
                        justify="between"
                        align="center"
                        wrap="wrap"
                        gap={3}
                        paddingInline={4}
                        paddingBlock={3}
                      >
                        <VStack gap={0} className="min-w-0 flex-1">
                          <Text type="body" weight="medium" className="truncate">
                            {clip.title || `Clip #${clip.clip_id}`}
                          </Text>
                          <Text type="supporting" color="secondary">
                            Published {formatTime(clip.published_at)} ({clip.age_hours.toFixed(0)}h ago) ·{" "}
                            <Num>{formatNumber(clip.views)}</Num> views ·{" "}
                            <Num>{clip.apv_pct.toFixed(1)}%</Num> APV
                          </Text>
                        </VStack>
                        <Badge tone="neutral">Pending Check</Badge>
                      </HStack>
                    ))}
                  </div>
                </VStack>
              )}

              {/* Evaluated Hits & Flops */}
              {data && data.recent_evaluated.length > 0 ? (
                <VStack gap={2}>
                  <HStack justify="between" align="center">
                    <Text type="label" weight="semibold">
                      Recent Post-Mortem Verdicts
                    </Text>
                    <Link href="/memory" type="supporting">
                      Open Memory &amp; Lessons →
                    </Link>
                  </HStack>

                  <div className="divide-y divide-hairline rounded-element border border-hairline">
                    {data.recent_evaluated.map((clip) => {
                      const isHit = clip.postmortem_status === "hit";
                      const isFlop = clip.postmortem_status === "flop";
                      const hitCopyKey = `hit-${clip.clip_id}`;
                      const flopCopyKey = `flop-${clip.clip_id}`;

                      return (
                        <VStack key={clip.clip_id} gap={2} paddingInline={4} paddingBlock={3}>
                          <HStack justify="between" align="center" wrap="wrap" gap={3}>
                            <HStack gap={2} align="center" className="min-w-0 flex-1">
                              {isHit ? (
                                <Badge tone="ok">{`HIT (${clip.times_normal.toFixed(1)}x)`}</Badge>
                              ) : isFlop ? (
                                <Badge tone="warn">{`FLOP (${clip.times_normal.toFixed(1)}x)`}</Badge>
                              ) : (
                                <Badge tone="neutral">{`NORMAL (${clip.times_normal.toFixed(1)}x)`}</Badge>
                              )}
                              <Text type="body" weight="medium" className="truncate">
                                {clip.title || `Clip #${clip.clip_id}`}
                              </Text>
                            </HStack>

                            <HStack gap={2} align="center" wrap="wrap">
                              <Text type="supporting" color="secondary" hasTabularNumbers>
                                {formatNumber(clip.views)} views · {clip.apv_pct.toFixed(1)}% APV
                              </Text>
                              {isHit && clip.remix_prompt && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  label={
                                    copiedKey === hitCopyKey
                                      ? "Copied Prompt"
                                      : "Copy 3-Hook Remix Prompt"
                                  }
                                  icon={
                                    copiedKey === hitCopyKey ? (
                                      <Check size={13} />
                                    ) : (
                                      <Sparkles size={13} />
                                    )
                                  }
                                  onClick={() => void handleCopy(hitCopyKey, clip.remix_prompt!)}
                                />
                              )}
                              {isFlop && clip.lesson_draft_packet && (
                                <>
                                  <Button
                                    size="sm"
                                    variant="secondary"
                                    label={
                                      copiedKey === flopCopyKey
                                        ? "Copied Packet"
                                        : "Copy Lesson Draft Packet"
                                    }
                                    icon={
                                      copiedKey === flopCopyKey ? (
                                        <Check size={13} />
                                      ) : (
                                        <Clipboard size={13} />
                                      )
                                    }
                                    onClick={() =>
                                      void handleCopy(flopCopyKey, clip.lesson_draft_packet!)
                                    }
                                  />
                                  <Button
                                    size="sm"
                                    variant="primary"
                                    label="Save Pending Lesson"
                                    icon={<FilePlus2 size={13} />}
                                    onClick={() => openLessonModal(clip)}
                                  />
                                </>
                              )}
                            </HStack>
                          </HStack>
                          {(clip.hook_shape || clip.engine_used) && (
                            <Text type="supporting" color="secondary">
                              {clip.hook_shape ? `Shape: ${clip.hook_shape}` : ""}
                              {clip.hook_shape && clip.engine_used ? " · " : ""}
                              {clip.engine_used ? `Engine: ${clip.engine_used}` : ""}
                            </Text>
                          )}
                        </VStack>
                      );
                    })}
                  </div>
                </VStack>
              ) : (
                readyCount === 0 && (
                  <EmptyState
                    title="No mature clips ready for Day-3 check yet"
                    description="Once published Shorts pass 72 hours, run Day-3 Check here to compare views and shares against your 30-clip channel median."
                  />
                )
              )}
            </>
          )}
        </VStack>
      </Panel>

      {/* Save Pending Lesson Dialog */}
      <Dialog
        isOpen={Boolean(lessonClip)}
        onOpenChange={(open) => {
          if (!open) setLessonClip(null);
        }}
        width={600}
        purpose="form"
        padding={5}
      >
        {lessonClip && (
          <VStack gap={4}>
            <DialogHeader
              title="Save Pending Channel Lesson"
              subtitle={`From Clip #${lessonClip.clip_id} (${lessonClip.times_normal.toFixed(2)}x median). Lessons start as Pending Approval.`}
              hasDivider
              onOpenChange={(open) => {
                if (!open) setLessonClip(null);
              }}
            />

            <Field label='Lesson Rule ("When we [action], [measured outcome]. Next: [single change].")'>
              <Textarea
                value={lessonText}
                onChange={(e) => setLessonText(e.target.value)}
                rows={4}
                placeholder="When we ..., clip hit ... Next: ..."
              />
            </Field>

            <Text type="supporting" color="secondary">
              Evidence linked: Clip #{lessonClip.clip_id} (1 clip → labeled{" "}
              <strong>Hunch</strong> until corroborated by 2+ clips). You must explicitly approve
              this lesson on the Memory &amp; Lessons page before it is injected into Gemini Check
              Packets.
            </Text>

            <Divider />

            <HStack justify="end" gap={2}>
              <Button
                size="sm"
                variant="secondary"
                label="Cancel"
                onClick={() => setLessonClip(null)}
              />
              <Button
                size="sm"
                variant="primary"
                label={savingLesson ? "Saving..." : "Save as Pending Approval"}
                isLoading={savingLesson}
                isDisabled={savingLesson || lessonText.trim().length < 6}
                onClick={() => void savePendingLesson()}
              />
            </HStack>
          </VStack>
        )}
      </Dialog>
    </>
  );
}
