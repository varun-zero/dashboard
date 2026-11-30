import type { CSSProperties } from "react";
import {
  AbsoluteFill,
  Audio,
  Video,
  useCurrentFrame,
  useVideoConfig,
  type CalculateMetadataFunction,
} from "remotion";
import { HookBanner } from "../components/HookBanner";
import { KineticCaptions } from "../components/KineticCaptions";
import { ProgressBar } from "../components/ProgressBar";
import { SAFE_ZONE, VIDEO_HEIGHT, VIDEO_WIDTH } from "../constants";
import type { EditSpecProps } from "../types";

export const calculateMetadata: CalculateMetadataFunction<EditSpecProps> = ({ props }) => ({
  durationInFrames: Math.max(1, Math.ceil(props.duration_sec * props.fps)),
  fps: props.fps || 30,
  width: VIDEO_WIDTH,
  height: VIDEO_HEIGHT,
});

const stage: CSSProperties = {
  width: VIDEO_WIDTH,
  height: VIDEO_HEIGHT,
  background: "#0F1115",
  overflow: "hidden",
};

export const ShortMaster: React.FC<EditSpecProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const theme = props.theme_data;

  return (
    <AbsoluteFill style={stage}>
      <Video
        src={props.video_url}
        muted
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
      {props.audio_url ? <Audio src={props.audio_url} /> : null}
      <ProgressBar theme={theme} durationSec={props.duration_sec} />
      <HookBanner hook={props.hook} theme={theme} />
      <KineticCaptions words={props.captions} theme={theme} />
      <div
        style={{
          position: "absolute",
          left: SAFE_ZONE.left,
          right: SAFE_ZONE.right,
          top: SAFE_ZONE.top,
          bottom: SAFE_ZONE.bottom,
          border: `3px solid ${theme.safe_zone_color}44`,
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: 24,
          right: SAFE_ZONE.right,
          color: theme.accent_color,
          fontFamily: theme.font_family,
          fontSize: 20,
          opacity: time > 0.4 ? 0.8 : 0,
        }}
      >
        {props.channel_slug}/{props.lead_id}
      </div>
    </AbsoluteFill>
  );
};
