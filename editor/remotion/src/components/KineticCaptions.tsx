import type { CSSProperties } from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { CaptionWord, ThemeData } from "../types";
import { SAFE_ZONE } from "../constants";

const CHUNK_SIZE = 3;

const chunk = (words: CaptionWord[]) => {
  const groups: { start: number; end: number; words: CaptionWord[] }[] = [];
  for (let i = 0; i < words.length; i += CHUNK_SIZE) {
    const slice = words.slice(i, i + CHUNK_SIZE);
    if (!slice.length) continue;
    groups.push({
      start: slice[0].start,
      end: Math.max(slice[slice.length - 1].end, slice[0].start + 0.15),
      words: slice,
    });
  }
  return groups;
};

export const KineticCaptions: React.FC<{ words: CaptionWord[]; theme: ThemeData }> = ({
  words,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const groups = chunk(words);

  const container: CSSProperties = {
    position: "absolute",
    left: SAFE_ZONE.left,
    right: SAFE_ZONE.right,
    bottom: SAFE_ZONE.bottom - 40,
    minHeight: 160,
    display: "flex",
    alignItems: "flex-end",
    justifyContent: "center",
    textAlign: "center",
  };

  return (
    <div style={container}>
      {groups.map((group, index) => {
        const visible = time >= group.start && time <= group.end;
        const fade = interpolate(
          time,
          [group.start, group.start + 0.08, group.end - 0.08, group.end],
          [0, 1, 1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        );
        return (
          <div
            key={index}
            style={{
              position: "absolute",
              bottom: 0,
              opacity: visible ? fade : 0,
              fontSize: 56,
              fontWeight: 900,
              lineHeight: 1.18,
              color: theme.text_color,
              fontFamily: theme.font_family,
              background: theme.caption_bg,
              padding: "8px 16px",
              borderRadius: 10,
              textShadow: "0 4px 14px rgba(0,0,0,0.9)",
            }}
          >
            {group.words.map((word, wordIndex) => {
              const active = time >= word.start && time <= word.end;
              return (
                <span
                  key={wordIndex}
                  style={{
                    display: "inline-block",
                    margin: "0 5px",
                    color: active ? theme.accent_color : theme.text_color,
                    transform: active ? "scale(1.08)" : "scale(1)",
                  }}
                >
                  {word.word}
                </span>
              );
            })}
          </div>
        );
      })}
    </div>
  );
};
