"use client";

import { ClipboardCheck, Copy, ExternalLink, Sparkles } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { HStack } from "@astryxdesign/core/HStack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import type { Clip } from "@/types";
import { Badge } from "./ui";

const LABELS = ["HOOK", "READABILITY/SPEED", "VISUALS/SAFE-ZONE", "AUDIO/SFX", "CLAIMS", "ACTION"] as const;

export function splitAuditNotes(raw: string | null | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  if (!raw) return out;
  const parts = raw
    .split("|")
    .map((part) => part.trim())
    .filter(Boolean);
  for (const part of parts) {
    const match = part.match(/^\[([^\]]+)\]\s*:\s*(.*)$/);
    if (match) {
      out[match[1].trim().toUpperCase()] = match[2].trim();
      continue;
    }
    const bare = part.match(/^\[([^\]]+)\]\s*(.*)$/);
    if (bare) {
      out[bare[1].trim().toUpperCase()] = bare[2].trim();
    } else if (!out.NOTES) {
      out.NOTES = part;
    }
  }
  return out;
}

export default function GeminiAuditSection({
  clip,
  onOpenReview,
  onApplyTitleTags,
}: {
  clip: Clip | null;
  onOpenReview?: () => void;
  onApplyTitleTags?: (clip: Clip) => void;
}) {
  if (!clip) return null;

  const hasAudit = clip.gemini_verdict !== "pending";
  const score = clip.gemini_score ?? 0;
  const tone = score >= 8 ? "ok" : score >= 6 ? "warn" : "danger";
  const notes = splitAuditNotes(clip.gemini_notes);
  const action = notes.ACTION || "";

  const copyAction = async () => {
    try {
      await navigator.clipboard.writeText(action);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <Card variant="muted" padding={4} elevation="none">
      <VStack gap={3}>
        <HStack justify="between" align="center">
          <Text type="supporting" weight="semibold" color="primary">
            Gemini Audit &amp; Review
          </Text>
          {hasAudit ? (
            <Badge tone={tone}>{score} / 10</Badge>
          ) : null}
        </HStack>

        {!hasAudit ? (
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Awaiting Gemini v2 Audit
            </Text>
            {onOpenReview ? (
              <Button
                size="sm"
                variant="primary"
                label="Open Gemini Review"
                icon={<ExternalLink size={13} />}
                onClick={onOpenReview}
              />
            ) : null}
          </VStack>
        ) : (
          <>
            <HStack gap={2} wrap="wrap">
              <Badge tone={clip.gemini_verdict === "approved" ? "ok" : "danger"}>
                {clip.gemini_verdict.toUpperCase()}
              </Badge>
              <Badge tone="neutral">Originality: {clip.gemini_notes.toLowerCase().includes("originality fail") ? "FAIL" : "PASS"}</Badge>
              <Badge tone={clip.gemini_notes.toLowerCase().includes("visual_qc fail") ? "danger" : "ok"}>
                Visual QC: {clip.gemini_notes.toLowerCase().includes("visual_qc fail") ? "FAIL" : "PASS"}
              </Badge>
            </HStack>

            <VStack gap={2}>
              <Text type="supporting" color="secondary">
                Suggested title: <span className="font-medium text-ink">{clip.title || "—"}</span>
              </Text>
              <Text type="supporting" color="secondary">
                Tags: <span className="font-mono text-[11px] text-ink">{clip.tags.join(", ") || "—"}</span>
              </Text>
              {onApplyTitleTags ? (
                <Button
                  size="sm"
                  variant="secondary"
                  label="Apply Title & Tags to Clip"
                  icon={<ClipboardCheck size={13} />}
                  onClick={() => onApplyTitleTags(clip)}
                />
              ) : null}
            </VStack>

            {Object.keys(notes).length > 0 ? (
              <VStack gap={1.5}>
                {LABELS.map((label) =>
                  notes[label] ? (
                    <div key={label} className="flex gap-2 border-b border-hairline pb-1.5 text-[11px]">
                      <span className="w-[132px] shrink-0 font-semibold uppercase tracking-[0.06em] text-secondary">
                        {label}
                      </span>
                      <span className="text-ink">{notes[label]}</span>
                    </div>
                  ) : null
                )}
                {notes.NOTES ? (
                  <div className="flex gap-2 text-[11px]">
                    <span className="w-[132px] shrink-0 font-semibold uppercase tracking-[0.06em] text-secondary">Notes</span>
                    <span className="text-ink">{notes.NOTES}</span>
                  </div>
                ) : null}
              </VStack>
            ) : (
              <Text type="supporting" color="secondary">{clip.gemini_notes}</Text>
            )}

            {clip.gemini_verdict === "revise" && action ? (
              <Button
                size="sm"
                variant="primary"
                label="Copy [ACTION] Fix for OpenCode"
                icon={<Copy size={13} />}
                onClick={() => void copyAction()}
              />
            ) : null}
          </>
        )}
      </VStack>
    </Card>
  );
}
