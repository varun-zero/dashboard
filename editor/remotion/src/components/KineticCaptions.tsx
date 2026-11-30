import { useMemo, type CSSProperties } from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { CaptionWord, ThemeData } from "../types";
import { SAFE_ZONE } from "../constants";

const TARGET_WORDS = 3;
const HARD_MAX_WORDS = 5;
const MIN_HOLD_SEC = 0.45;
const MAX_WPS = 3.5;
const PHRASE_GAP_SEC = 0.65;
const SENTENCE_END = /[.!?]+["')\]]*$/;

const HANGING_CONNECTORS = new Set([
  "the", "a", "an", "and", "but", "or", "to", "of", "in",
  "for", "with", "on", "at", "is", "are",
]);

const cleanToken = (word: string) =>
  word.trim().replace(/^[^A-Za-z0-9']+|[^A-Za-z0-9']+$/g, "").toLowerCase();

const endsPhrase = (curr: CaptionWord, next?: CaptionWord) => {
  if (!next) return true;
  if (SENTENCE_END.test(curr.word.trim())) return true;
  return next.start - curr.end > PHRASE_GAP_SEC;
};

/**
 * Strictly forward-only chunker. Every spoken word is rendered exactly once.
 * A trailing connector is never deleted: we either pull one extra word in
 * (up to 5 words) or move that word to the next group so it still appears.
 */
const chunk = (words: CaptionWord[]) => {
  const groups: CaptionWord[][] = [];
  let pending: CaptionWord[] = [];
  let i = 0;

  while (i < words.length || pending.length > 0) {
    const group: CaptionWord[] = [];
    while (group.length < TARGET_WORDS && pending.length > 0) {
      group.push(pending.shift()!);
    }
    while (i < words.length && group.length < TARGET_WORDS) {
      group.push(words[i]);
      i += 1;
      if (endsPhrase(group[group.length - 1], words[i])) break;
    }

    if (
      group.length > 0 &&
      HANGING_CONNECTORS.has(cleanToken(group[group.length - 1].word))
    ) {
      if (i < words.length && group.length < HARD_MAX_WORDS) {
        group.push(words[i]);
        i += 1;
      } else if (group.length >= 3 && group.length > 1) {
        // Split one word earlier, but keep the word for the next group.
        pending.unshift(group.pop()!);
      } else if (i < words.length) {
        group.push(words[i]);
        i += 1;
      }
    }

    if (group.length > 0) groups.push(group);
  }

  // If the very last group ends on a connector, merge it into its predecessor
  // rather than dropping the word.
  if (groups.length > 1) {
    const last = groups[groups.length - 1];
    if (
      HANGING_CONNECTORS.has(cleanToken(last[last.length - 1].word)) &&
      groups[groups.length - 2].length < HARD_MAX_WORDS
    ) {
      groups[groups.length - 2] = groups[groups.length - 2].concat(groups.pop()!);
    }
  }

  return groups.map((group, idx) => {
    const start = group[0].start;
    const naturalEnd = group[group.length - 1].end;
    const desiredEnd = Math.max(
      naturalEnd,
      start + MIN_HOLD_SEC,
      start + group.length / MAX_WPS
    );
    let end = desiredEnd;
    if (idx + 1 < groups.length) {
      const nextStart = groups[idx + 1][0].start;
      end =
        nextStart > start + 0.15
          ? Math.min(desiredEnd, Math.max(naturalEnd, nextStart - 0.01))
          : Math.max(naturalEnd, start + 0.15);
    }
    return { start, end: Math.max(end, start + 0.15), words: group };
  });
};

export const KineticCaptions: React.FC<{ words: CaptionWord[]; theme: ThemeData }> = ({
  words,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const groups = useMemo(() => chunk(words), [words]);
  const pillBg = theme.caption_bg || "rgba(15, 23, 42, 0.85)";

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
              display: "inline-flex",
              flexWrap: "wrap",
              alignItems: "baseline",
              justifyContent: "center",
              gap: "6px 18px",
              opacity: visible ? fade : 0,
              fontSize: 56,
              fontWeight: 900,
              lineHeight: 1.2,
              color: theme.text_color,
              background: pillBg,
              padding: "10px 22px",
              borderRadius: 14,
              textShadow: "0 2px 8px rgba(0,0,0,0.8)",
              maxWidth: "100%",
            }}
          >
            {group.words.map((word, wordIndex) => {
              const active = time >= word.start && time <= word.end;
              const label = word.word.trim();
              return (
                <span
                  key={wordIndex}
                  style={{
                    display: "inline-block",
                    padding: "0 2px",
                    whiteSpace: "nowrap",
                    color: active ? theme.accent_color : theme.text_color,
                    transform: active ? "scale(1.06)" : "scale(1)",
                    transformOrigin: "center bottom",
                  }}
                >
                  {label}
                </span>
              );
            })}
          </div>
        );
      })}
    </div>
  );
};
