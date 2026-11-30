"use client";

import { Film } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function VideoPreview({ src, title }: { src: string | null; title?: string }) {
  if (!src) {
    return (
      <div className="flex aspect-[9/16] w-full flex-col items-center justify-center gap-2 rounded-card border border-hairline bg-subtle text-quiet">
        <Film size={18} strokeWidth={1.6} />
        <span className="font-mono text-[10px] uppercase tracking-[0.06em]">No edit attached</span>
      </div>
    );
  }

  const absolute = src.startsWith("http") ? src : `${API_BASE}${src}`;
  return (
    <div className="relative aspect-[9/16] w-full overflow-hidden rounded-card border border-hairline bg-[#08090B]">
      <video
        className="h-full w-full object-contain"
        controls
        playsInline
        preload="metadata"
        src={absolute}
        aria-label={title || "Vertical edit preview"}
      >
        Your browser does not support HTML5 video.
      </video>
    </div>
  );
}
