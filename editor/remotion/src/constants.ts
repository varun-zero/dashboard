import type { CSSProperties } from "react";

/** Conservative YouTube Shorts mobile safe zone in 1080x1920 pixels. */
export const SAFE_ZONE = {
  top: 288,
  bottom: 672,
  left: 48,
  right: 192,
} as const;

export const VIDEO_WIDTH = 1080;
export const VIDEO_HEIGHT = 1920;
export const VIDEO_FPS = 30;

export const SAFE_BOX_STYLE: CSSProperties = {
  position: "absolute",
  left: SAFE_ZONE.left,
  right: SAFE_ZONE.right,
  top: SAFE_ZONE.top,
  bottom: SAFE_ZONE.bottom,
  border: `3px solid rgba(245, 158, 11, 0.55)`,
  pointerEvents: "none",
};
