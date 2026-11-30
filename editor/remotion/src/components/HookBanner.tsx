import type { CSSProperties } from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { HookConfig, ThemeData } from "../types";
import { SAFE_ZONE } from "../constants";

export const HookBanner: React.FC<{ hook: HookConfig; theme: ThemeData }> = ({ hook, theme }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const duration = Math.max(2.2, Math.min(3.5, hook.duration_sec || 2.6));

  if (!hook.headline || time > duration) return null;

  const opacity = interpolate(
    time,
    [0, 0.2, duration - 0.25, duration],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const translateY = interpolate(time, [0, 0.35], [-28, 0], {
    extrapolateRight: "clamp",
  });

  const style: CSSProperties = {
    position: "absolute",
    left: SAFE_ZONE.left + 24,
    right: SAFE_ZONE.right + 24,
    top: SAFE_ZONE.top + 40,
    background: theme.hook_bg,
    border: `2px solid ${theme.accent_color}`,
    borderRadius: 14,
    padding: "24px 28px",
    color: theme.text_color,
    fontFamily: theme.font_family,
    boxShadow: "0 12px 32px rgba(0,0,0,0.45)",
    opacity,
    transform: `translateY(${translateY}px)`,
  };

  return (
    <div style={style}>
      <div style={{ fontSize: 48, fontWeight: 800, lineHeight: 1.15 }}>{hook.headline}</div>
      {hook.subtext ? (
        <div style={{ marginTop: 10, fontSize: 28, opacity: 0.88 }}>{hook.subtext}</div>
      ) : null}
    </div>
  );
};
