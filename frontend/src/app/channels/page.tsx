"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Copy, KeyRound, Link2, Pencil, Plus, Save, Trash2, Unplug } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { IconButton } from "@astryxdesign/core/IconButton";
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
  PageHeader,
  Panel,
  PanelHeader,
  Select,
  Textarea,
} from "@/components/ui";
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
  name: "",
  slug: "",
  niche_category: "",
  target_daily_uploads: 1,
  slot_1_time: "09:00",
  slot_2_time: "20:00",
  timezone: "America/New_York",
  gemini_rulebook: "",
};

const TIMEZONES = [
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Kolkata",
  "Asia/Singapore",
  "Australia/Sydney",
  "UTC",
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
    if (oauth === "connected") setNotice("YouTube channel connected.");
    if (oauth === "denied") setError("OAuth authorization was denied.");
  }, [load]);

  const runTask = async (task: () => Promise<unknown>, message: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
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
    setBusy(true);
    setError(null);
    setNotice(null);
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
        await apiFetch(`/api/channels/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setNotice("Channel updated.");
      } else {
        await apiFetch<Channel>("/api/channels", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setNotice("Channel created.");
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
      name: channel.name,
      slug: channel.slug,
      niche_category: channel.niche_category,
      target_daily_uploads: channel.target_daily_uploads,
      slot_1_time: channel.slot_1_time,
      slot_2_time: channel.slot_2_time,
      timezone: channel.timezone,
      gemini_rulebook: channel.gemini_rulebook,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const connect = async (channel: Channel) => {
    setOauthBusy(channel.id);
    setError(null);
    setNotice(null);
    try {
      const result = await apiFetch<{ authorization_url: string }>(
        `/api/channels/oauth/start?channel_id=${channel.id}`
      );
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
        subtitle="Manage Brand Account OAuth tokens, upload ramp slots, and channel rulebooks."
        right={
          <Badge
            tone={credentials?.client_secrets_present ? "ok" : "danger"}
            icon={<KeyRound size={12} />}
          >
            {credentials?.client_secrets_present ? "Credentials ready" : "Credentials missing"}
          </Badge>
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError(null)} />
      <NoticeBanner message={notice} onDismiss={() => setNotice(null)} />

      {loading ? (
        <Panel>
          <LoadingState />
        </Panel>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[380px_minmax(0,1fr)]">
          <Panel>
            <PanelHeader title={editingId ? `Edit Channel #${editingId}` : "Add Channel"} />
            <VStack gap={4} padding={4}>
              <Field label="Channel Name">
                <Input
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                  placeholder="e.g. WaveCutsFM"
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Slug (auto)">
                  <Input
                    value={draft.slug}
                    onChange={(e) => setDraft({ ...draft, slug: e.target.value })}
                    placeholder="wavecutsfm"
                  />
                </Field>
                <Field label="Niche Category">
                  <Input
                    value={draft.niche_category}
                    onChange={(e) => setDraft({ ...draft, niche_category: e.target.value })}
                    placeholder="Music & Culture"
                  />
                </Field>
                <Field label="Daily Ramp">
                  <Select
                    value={draft.target_daily_uploads}
                    onChange={(e) =>
                      setDraft({ ...draft, target_daily_uploads: Number(e.target.value) })
                    }
                  >
                    <option value={1}>1 / day</option>
                    <option value={2}>2 / day</option>
                  </Select>
                </Field>
                <Field label="Timezone">
                  <Select
                    value={draft.timezone}
                    onChange={(e) => setDraft({ ...draft, timezone: e.target.value })}
                  >
                    {TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Slot 1">
                  <Input
                    type="time"
                    value={draft.slot_1_time}
                    onChange={(e) => setDraft({ ...draft, slot_1_time: e.target.value })}
                  />
                </Field>
                <Field label="Slot 2">
                  <Input
                    type="time"
                    value={draft.slot_2_time}
                    onChange={(e) => setDraft({ ...draft, slot_2_time: e.target.value })}
                  />
                </Field>
              </div>
              <Field label="Gemini Rulebook">
                <Textarea
                  value={draft.gemini_rulebook}
                  onChange={(e) => setDraft({ ...draft, gemini_rulebook: e.target.value })}
                  className="h-36 font-mono text-[12px]"
                  placeholder="Channel voice, caption rules, and originality checklist..."
                />
              </Field>
              <HStack gap={2}>
                <Button
                  variant="primary"
                  label={editingId ? "Update channel" : "Create channel"}
                  icon={editingId ? <Save size={14} /> : <Plus size={14} />}
                  isDisabled={busy || !draft.name.trim()}
                  isLoading={busy}
                  onClick={() => void save()}
                />
                {editingId && (
                  <Button
                    variant="secondary"
                    label="Cancel"
                    onClick={() => {
                      setEditingId(null);
                      setDraft(emptyDraft);
                    }}
                  />
                )}
              </HStack>
            </VStack>
          </Panel>

          <Panel>
            <PanelHeader
              title="Registered Channels"
              subtitle={`${credentials?.connected_channels ?? 0} of ${channels.length} connected via YouTube OAuth`}
            />
            {channels.length === 0 ? (
              <EmptyState
                title="No channels registered"
                description="Create a channel profile on the left to connect YouTube OAuth and schedule Shorts."
              />
            ) : (
              <div className="divide-y divide-hairline">
                {channels.map((channel) => (
                  <VStack key={channel.id} gap={3} padding={4}>
                    <HStack justify="between" align="start" wrap="wrap" gap={3}>
                      <VStack gap={1} className="min-w-0">
                        <HStack gap={2} align="center" wrap="wrap">
                          <Heading level={4}>{channel.name}</Heading>
                          <Badge tone={channel.is_authenticated ? "ok" : "danger"}>
                            {channel.is_authenticated ? "Connected" : "Not linked"}
                          </Badge>
                          {copied === channel.id && (
                            <Check size={14} className="text-ok" aria-label="Copied" />
                          )}
                        </HStack>
                        <Text type="supporting" color="secondary" hasTabularNumbers>
                          {channel.niche_category} · {channel.target_daily_uploads}/day ·{" "}
                          {channel.slot_1_time} {channel.timezone}
                        </Text>
                      </VStack>

                      <HStack gap={2} wrap="wrap" align="center">
                        {channel.is_authenticated ? (
                          <>
                            <Button
                              size="sm"
                              variant="secondary"
                              label="Sync ID"
                              isDisabled={busy}
                              onClick={() =>
                                void runTask(
                                  () =>
                                    apiFetch(`/api/channels/${channel.id}/sync-identity`, {
                                      method: "POST",
                                    }),
                                  "Synced channel identity."
                                )
                              }
                            />
                            <Button
                              size="sm"
                              variant="destructive"
                              label="Disconnect"
                              icon={<Unplug size={13} />}
                              isDisabled={busy}
                              onClick={() =>
                                void runTask(
                                  () =>
                                    apiFetch(`/api/channels/${channel.id}/disconnect`, {
                                      method: "POST",
                                    }),
                                  "Channel disconnected."
                                )
                              }
                            />
                          </>
                        ) : (
                          <Button
                            size="sm"
                            variant="primary"
                            label={oauthBusy === channel.id ? "Connecting..." : "Connect YouTube"}
                            icon={<Link2 size={13} />}
                            isLoading={oauthBusy === channel.id}
                            isDisabled={
                              !credentials?.client_secrets_present || oauthBusy === channel.id
                            }
                            onClick={() => void connect(channel)}
                          />
                        )}
                        <Button
                          size="sm"
                          variant="secondary"
                          label="Edit"
                          icon={<Pencil size={13} />}
                          isDisabled={busy}
                          onClick={() => edit(channel)}
                        />
                        <IconButton
                          size="sm"
                          variant="destructive"
                          label={`Delete ${channel.name}`}
                          tooltip={`Delete ${channel.name}`}
                          icon={<Trash2 size={13} />}
                          isDisabled={busy}
                          onClick={() =>
                            void runTask(
                              () => apiFetch(`/api/channels/${channel.id}`, { method: "DELETE" }),
                              `Deleted ${channel.name}.`
                            )
                          }
                        />
                      </HStack>
                    </HStack>

                    <div className="grid grid-cols-1 gap-px overflow-hidden rounded-element border border-hairline bg-hairline sm:grid-cols-2">
                      <div className="min-w-0 bg-subtle px-3 py-2.5">
                        <Text type="supporting" color="secondary">
                          YouTube Channel ID
                        </Text>
                        <div className="mt-0.5 truncate font-mono text-[12px] text-ink">
                          {channel.youtube_channel_id ?? "--"}
                        </div>
                      </div>
                      <div className="min-w-0 bg-subtle px-3 py-2.5">
                        <Text type="supporting" color="secondary">
                          Token File
                        </Text>
                        <HStack justify="between" align="center" gap={2} className="mt-0.5">
                          <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-ink">
                            {channel.token_file_path ?? "--"}
                          </span>
                          {channel.token_file_path && (
                            <IconButton
                              size="sm"
                              variant="ghost"
                              label={`Copy token path for ${channel.name}`}
                              icon={<Copy size={13} />}
                              onClick={() => void copyToken(channel)}
                            />
                          )}
                        </HStack>
                      </div>
                    </div>

                    {channel.gemini_rulebook && (
                      <Collapsible
                        defaultIsOpen={false}
                        trigger={
                          <Text type="supporting" weight="medium" color="secondary">
                            Gemini Rulebook
                          </Text>
                        }
                      >
                        <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded-element border border-hairline bg-subtle p-3 font-mono text-[11px] leading-relaxed text-secondary">
                          {channel.gemini_rulebook}
                        </pre>
                      </Collapsible>
                    )}
                  </VStack>
                ))}
              </div>
            )}
          </Panel>
        </div>
      )}
    </>
  );
}
