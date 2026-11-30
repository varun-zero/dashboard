import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { ThemeData } from "../types";

export const ProgressBar: React.FC<{ theme: ThemeData; durationSec: number }> = ({
  theme,
  durationSec,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = interpolate(frame / fps, [0, Math.max(durationSec, 0.1)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        height: 8,
        width: "100%",
        background: theme.accent_color,
        transformOrigin: "left center",
        transform: `scaleX(${progress})`,
        zIndex: 30,
      }}
    />
  );
};
