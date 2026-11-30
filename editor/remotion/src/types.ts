export interface CaptionWord {
  word: string;
  start: number;
  end: number;
}

export interface HookConfig {
  headline: string;
  subtext: string;
  duration_sec: number;
}

export interface ThemeData {
  name: string;
  font_family: string;
  background_color: string;
  text_color: string;
  accent_color: string;
  hook_bg: string;
  caption_bg: string;
  safe_zone_color: string;
}

/** Mirrors EditSpec; snake_case is kept so Python props need no translation. */
export interface EditSpecProps {
  [key: string]: unknown;
  channel_slug: string;
  lead_id: string;
  engine: "hyperframes" | "remotion";
  quality: "draft" | "delivery" | "high";
  theme: string;
  layout_mode: "full_vertical" | "blurred_backdrop" | "face_track" | "split_screen";
  duration_sec: number;
  fps: number;
  video_url: string;
  audio_url: string | null;
  output_basename: string | null;
  hook: HookConfig;
  captions: CaptionWord[];
  theme_data: ThemeData;
  show_safe_zone?: boolean;
}

export const defaultProps: EditSpecProps = {
  channel_slug: "preview",
  lead_id: "000",
  engine: "remotion",
  quality: "draft",
  theme: "tech-ai",
  layout_mode: "blurred_backdrop",
  duration_sec: 4,
  fps: 30,
  video_url: "http://127.0.0.1:9000/prepared.mp4",
  audio_url: null,
  output_basename: null,
  hook: { headline: "SHORTS TEST", subtext: "", duration_sec: 3 },
  captions: [],
  theme_data: {
    name: "tech-ai",
    font_family: "ui-monospace, Menlo, Consolas, monospace",
    background_color: "#0F1115",
    text_color: "#F8FAFC",
    accent_color: "#F59E0B",
    hook_bg: "rgba(15,17,21,0.92)",
    caption_bg: "rgba(15,17,21,0.62)",
    safe_zone_color: "#F59E0B",
  },
};
