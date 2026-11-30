"use client";

import { useEffect, useState } from "react";
import { Check, Clipboard, Download, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Clip, GeminiPacket } from "@/types";
import { Badge, Button, ErrorBanner, Textarea } from "./ui";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function GeminiModal({ clip, onClose, onApplied }: {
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

  useEffect(() => {
    if (!clip) return;
    let mounted = true;
    setPacket("");
    setReply("");
    setCopied(false);
    setError(null);
    setLoading(true);
    apiFetch<GeminiPacket>(`/api/queue/clips/${clip.id}/gemini-packet`)
      .then((data) => { if (mounted) setPacket(data.packet); })
      .catch((err) => { if (mounted) setError(err instanceof Error ? err.message : String(err)); })
      .finally(() => { if (mounted) setLoading(false); });
    return () => { mounted = false; };
  }, [clip]);

  if (!clip) return null;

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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4" role="dialog" aria-modal="true">
      <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-card border border-hairline bg-surface shadow-card">
        <div className="flex h-12 items-center justify-between border-b border-hairline px-5">
          <div className="flex items-center gap-2">
            <h2 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Gemini Review</h2>
            {clip.gemini_verdict !== "pending" && (
              <Badge tone={clip.gemini_verdict === "approved" ? "ok" : "signal"}>
                {clip.gemini_verdict} · {clip.gemini_score ?? "--"}/10
              </Badge>
            )}
          </div>
          <button onClick={onClose} className="text-quiet hover:text-ink" aria-label="Close"><X size={16} /></button>
        </div>

        <div className="space-y-4 p-5">
          <ErrorBanner message={error} onDismiss={() => setError(null)} />

          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Check packet</span>
              <Button size="sm" variant="primary" onClick={copy} disabled={!packet || loading}>
                {copied ? <Check size={13} /> : <Clipboard size={13} />}
                {copied ? "Copied" : "Copy packet"}
              </Button>
            </div>
            <Textarea id="gemini-packet" readOnly value={loading ? "Loading" : packet} className="h-40 font-mono text-[11px]" />
          </div>

          {clip.contact_sheet_url ? (
            <div className="rounded-card border border-hairline bg-subtle p-3">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Visual QC</span>
                <a
                  href={`${API_BASE}${clip.contact_sheet_url}`}
                  download
                  className="inline-flex h-7 items-center gap-1.5 rounded-[8px] border border-hairline bg-surface px-2.5 text-[11px] font-medium text-ink hover:bg-hover"
                >
                  <Download size={13} /> Download Contact Sheet
                </a>
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`${API_BASE}${clip.contact_sheet_url}`}
                alt="Contact sheet"
                className="max-h-52 w-full rounded-[8px] border border-hairline object-contain"
              />
            </div>
          ) : null}

          <div>
            <span className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">Gemini reply</span>
            <Textarea
              value={reply}
              onChange={(e) => setReply(e.target.value)}
              placeholder={"SCORE: 9\nVERDICT: APPROVED\nTITLE: ...\nTAGS: ...\nNOTES: ...\nVISUAL_QC: PASS"}
              className="h-36 font-mono text-[11px]"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-hairline px-5 py-3">
          <Button size="sm" onClick={onClose}>Cancel</Button>
          <Button size="sm" variant="primary" onClick={apply} disabled={saving || !reply.trim()}>
            {saving ? "Applying" : "Apply verdict"}
          </Button>
        </div>
      </div>
    </div>
  );
}
