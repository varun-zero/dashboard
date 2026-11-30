import type { CSSProperties } from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { CaptionWord, ThemeData } from "../types";
import { SAFE_ZONE } from "../constants";

const TARGET_WORDS = 3;
const MAX_WORDS = 4;
const MIN_HOLD_SEC = 0.45;
const MAX_WPS = 3.5;
const MAX_PULL_CHARS = 22;
const PHRASE_GAP_SEC = 0.65;

const HANGING_CONNECTORS = new Set([
  "the",
  "a",
  "an",
  "and",
  "but",
  "or",
  "to",
  "of",
  "in",
  "for",
  "with",
  "on",
  "at",
  "is",
  "are",
]);

const cleanToken = (word: string) =>
  word
    .trim()
    .replace(/^[^A-Za-z0-9']+|[^A-Za-z0-9']+$/g, "")
    .toLowerCase();

const endsPhrase = (curr: CaptionWord, next?: CaptionWord) => {
  if (!next) return true;
  if (/[.!?]+["')\]]*$/.test(curr.word.trim())) return true;
  return next.start - curr.end > PHRASE_GAP_SEC;
};

const chunk = (words: CaptionWord[]) => {
  const rawGroups: CaptionWord[][] = [];
  let i = 0;
  while (i < words.length) {
    const group: CaptionWord[] = [];
    while (i < words.length && group.length < TARGET_WORDS) {
      const curr = words[i];
      const next = words[i + 1];
      group.push(curr);
      i += 1;
      if (endsPhrase(curr, next)) break;
    }

    while (group.length > 0 && i < words.length) {
      const last = group[group.length - 1];
      const next = words[i];
      if (endsPhrase(last, next) || !HANGING_CONNECTORS.has(cleanToken(last.word))) {
        break;
      }
      const candidateText = [...group, next].map((w) => w.word).join(" ");
      if (group.length < MAX_WORDS && candidateText.length <= MAX_PULL_CHARS) {
        group.push(next);
        i += 1;
        if (endsPhrase(next, words[i])) break;
      } else if (group.length > 1) {
        group.pop();
        i -= 1;
      } else {
        group.push(next);
        i += 1;
        break;
      }
    }

    if (group.length > 0) rawGroups.push(group);
  }

  return rawGroups.map((group, idx) => {
    const start = group[0].start;
    const naturalEnd = group[group.length - 1].end;
    const desiredEnd = Math.max(naturalEnd, start + MIN_HOLD_SEC, start + group.length / MAX_WPS);
    let end = desiredEnd;
    if (idx + 1 < rawGroups.length) {
      const nextStart = rawGroups[idx + 1][0].start;
      end = nextStart > start + 0.15 ? Math.min(desiredEnd, Math.max(naturalEnd, nextStart - 0.01)) : Math.max(naturalEnd, start + 0.15);
    }
    return {
      start,
      end: Math.max(end, start + 0.15),
      words: group,
    };
  });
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
    bottom: SAFE_ZONE.bottom,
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
