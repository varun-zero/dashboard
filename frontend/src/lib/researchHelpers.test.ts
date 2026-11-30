import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCompactNumber,
  formatRejectionSummary,
  formatRelativeAge,
  formatVelocity,
  getChannelPreset,
  isSafeHttpUrl,
  mergeChipInput,
  normalizeHandleChip,
  normalizeHashtagChip,
  parseCommaTerms,
} from "./researchHelpers";

test("getChannelPreset maps CastCutsFM and ByteCutsFM to niche-specific presets", () => {
  const cast = getChannelPreset({ slug: "castcutsfm", niche_category: "Podcasts & Streamers" });
  assert.ok(cast.hashtags.includes("podcast"));
  assert.ok(cast.handles.includes("@Flagrant"));

  const byte = getChannelPreset({ slug: "bytecutsfm", niche_category: "Tech, AI & Business" });
  assert.ok(byte.hashtags.includes("aitools"));
  assert.ok(byte.handles.includes("@Fireship"));
});

test("hashtag and handle chip normalization deduplicates and sanitizes inputs", () => {
  assert.equal(normalizeHashtagChip(" #Podcast! "), "podcast");
  assert.equal(normalizeHashtagChip("a"), null);

  assert.equal(normalizeHandleChip("Fireship"), "@Fireship");
  assert.equal(normalizeHandleChip("https://www.youtube.com/@MattWolfe/shorts"), "@MattWolfe");
  assert.equal(normalizeHandleChip("https://evil.example.com/@foo"), null);

  const mergedTags = mergeChipInput(["podcast"], "#Podcast, aitools  coding", "hashtag");
  assert.deepEqual(mergedTags, ["podcast", "aitools", "coding"]);

  const mergedHandles = mergeChipInput(["@Fireship"], "@fireship, TheoVon", "handle");
  assert.deepEqual(mergedHandles, ["@Fireship", "@TheoVon"]);
});

test("formatting helpers handle velocity, compact views, relative age, and safe URLs", () => {
  assert.equal(formatCompactNumber(52000), "52.0K");
  assert.equal(formatCompactNumber(1_450_000), "1.4M");
  assert.equal(formatVelocity(125_000), "125K/d");
  assert.equal(formatVelocity(0), "--");

  const now = Date.parse("2026-06-10T12:00:00Z");
  assert.equal(formatRelativeAge("2026-06-10", now), "today");
  assert.equal(formatRelativeAge("2026-06-07", now), "3d ago");
  assert.equal(formatRelativeAge("2021-06-01", now), "5y ago");

  assert.equal(isSafeHttpUrl("https://www.youtube.com/shorts/abc123"), true);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);

  assert.deepEqual(parseCommaTerms("compilation, reaction , "), ["compilation", "reaction"]);
  assert.equal(
    formatRejectionSummary({ non_short: 4, too_old: 2, low_views: 0 }),
    "4 non-Short / 16:9 · 2 too old"
  );
});
