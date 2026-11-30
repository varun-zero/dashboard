"use client";

import { useEffect, useState } from "react";
import { Check, Clipboard, Download } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Divider } from "@astryxdesign/core/Divider";
import { HStack } from "@astryxdesign/core/HStack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { API_BASE, apiFetch } from "@/lib/api";
import type { Clip, GeminiPacket } from "@/types";
import { Badge, ErrorBanner, Textarea } from "./ui";

export default function GeminiModal({
  clip,
  onClose,
  onApplied,
}: {
  clip: Clip | null;
  onClose: () => void;
  onApplied: (clip: Clip) => void;
}) {
  const [packet, setPacket] = useState("");
  const [reply, setReply] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const skillSlug =
    packet.match(/^@([\w-]+)-shorts-auditor-v2/m)?.[1] ??
    clip?.local_file_path?.split(/[\\/]/).pop()?.split("_")[0] ??
    "castcutsfm";
  const videoFileName = clip?.local_file_path?.split(/[\\/]/).pop() ?? null;
  const mp4Url = videoFileName
    ? `${API_BASE}/media/${encodeURIComponent(videoFileName)}`
    : null;

  useEffect(() => {
    if (!clip) return;
    let mounted = true;
    setPacket("");
    setReply("");
    setCopied(false);
    setError(null);
    setLoading(true);
    apiFetch<GeminiPacket>(`/api/queue/clips/${clip.id}/gemini-packet`)
      .then((data) => {
        if (mounted) setPacket(data.packet);
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [clip]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(packet);
    } catch {
      const area = document.getElementById("gemini-packet") as HTMLTextAreaElement | null;
      area?.select();
      document.execCommand("copy");
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };

  const apply = async () => {
    if (!clip) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiFetch<Clip>(`/api/queue/clips/${clip.id}/gemini-verdict`, {
        method: "POST",
        body: JSON.stringify({ raw_text: reply }),
      });
      onApplied(updated);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      isOpen={Boolean(clip)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      width={680}
      purpose="form"
      padding={5}
    >
      {clip && (
        <VStack gap={4}>
          <DialogHeader
            title="Gemini Review"
            subtitle={clip.title || `Clip #${clip.id}`}
            hasDivider
            onOpenChange={(open) => {
              if (!open) onClose();
            }}
            endContent={
              clip.gemini_verdict !== "pending" ? (
                <Badge tone={clip.gemini_verdict === "approved" ? "ok" : "signal"}>
                  {clip.gemini_verdict} · {clip.gemini_score ?? "--"}/10
                </Badge>
              ) : undefined
            }
          />

          <ErrorBanner message={error} onDismiss={() => setError(null)} />

          <VStack gap={2}>
            <HStack justify="between" align="center">
              <Text type="supporting" weight="medium" color="secondary">
                Check packet
              </Text>
              <Button
                size="sm"
                variant="primary"
                label={copied ? "Copied" : "Copy packet"}
                icon={copied ? <Check size={14} /> : <Clipboard size={14} />}
                onClick={() => void copy()}
                isDisabled={!packet || loading}
              />
            </HStack>
            <Text type="supporting" color="secondary" className="font-mono text-[10px]">
              Attach BOTH the .mp4 and _contact_sheet.jpg in Gemini chat and tag @{skillSlug}-shorts-auditor-v2.
            </Text>
            <Textarea
              id="gemini-packet"
              readOnly
              value={loading ? "Loading..." : packet}
              className="h-40 font-mono text-[12px]"
            />
          </VStack>

          {clip.contact_sheet_url || mp4Url ? (
            <Card variant="muted" padding={3} elevation="none">
              <VStack gap={2}>
                <HStack justify="between" align="center" wrap="wrap" gap={2}>
                  <Text type="supporting" weight="medium" color="secondary">
                    {clip.contact_sheet_url ? "Visual QC files" : "Rendered Short (.mp4)"}
                  </Text>
                  <HStack gap={2} wrap="wrap">
                    {mp4Url ? (
                      <a
                        href={mp4Url}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-[8px] border border-signal/40 bg-signal-soft px-3 text-[11px] font-medium text-signal hover:bg-signal/10"
                      >
                        <Download size={14} /> Download MP4
                      </a>
                    ) : null}
                    {clip.contact_sheet_url ? (
                      <a
                        href={`${API_BASE}${clip.contact_sheet_url}`}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-[8px] border border-hairline bg-surface px-3 text-[11px] font-medium text-ink hover:bg-hover"
                      >
                        <Download size={14} /> Download Contact Sheet
                      </a>
                    ) : null}
                  </HStack>
                </HStack>
                {clip.contact_sheet_url ? (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={`${API_BASE}${clip.contact_sheet_url}`}
                    alt="Contact sheet"
                    className="max-h-52 w-full rounded-inner border border-hairline object-contain"
                  />
                ) : null}
              </VStack>
            </Card>
          ) : null}

          <VStack gap={2}>
            <Text type="supporting" weight="medium" color="secondary">
              Gemini 7-line verdict reply
            </Text>
            <Textarea
              value={reply}
              onChange={(e) => setReply(e.target.value)}
              placeholder={
                "SCORE: 9\nORIGINALITY: PASS\nVISUAL_QC: PASS\nVERDICT: APPROVED\nTITLE: ...\nTAGS: ...\nNOTES: ..."
              }
              className="h-36 font-mono text-[12px]"
            />
          </VStack>

          <Divider />

          <HStack justify="end" gap={2}>
            <Button size="sm" variant="secondary" label="Cancel" onClick={onClose} />
            <Button
              size="sm"
              variant="primary"
              label={saving ? "Applying..." : "Apply verdict"}
              isLoading={saving}
              isDisabled={saving || !reply.trim()}
              onClick={() => void apply()}
            />
          </HStack>
        </VStack>
      )}
    </Dialog>
  );
}
