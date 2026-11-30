"use client";

import { Film } from "lucide-react";
import { Center } from "@astryxdesign/core/Center";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { API_BASE } from "@/lib/api";

export default function VideoPreview({ src, title }: { src: string | null; title?: string }) {
  if (!src) {
    return (
      <div className="aspect-[9/16] w-full overflow-hidden rounded-card border border-hairline bg-subtle">
        <Center height="100%">
          <VStack align="center" gap={2}>
            <Film size={20} strokeWidth={1.6} className="text-secondary" />
            <Text type="supporting" color="secondary">
              No edit attached
            </Text>
          </VStack>
        </Center>
      </div>
    );
  }

  const absolute = src.startsWith("http") ? src : `${API_BASE}${src}`;
  return (
    <div className="relative aspect-[9/16] w-full overflow-hidden rounded-card border border-hairline bg-canvas">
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
