import assert from "node:assert/strict";
import test from "node:test";
import {
  DEFAULT_EXCLUDE_INPUT,
  WATCHLIST_PACKS,
  filterPodcastLibrary,
  formatCompactNumber,
  formatPodcastCategoryLabel,
  formatRejectionSummary,
  formatRelativeAge,
  formatVelocity,
  getChannelPreset,
  getClipScoreTone,
  isSafeHttpUrl,
  mergeChipInput,
  normalizeHandleChip,
  normalizeHashtagChip,
  parseCommaTerms,
} from "./researchHelpers";

test("getChannelPreset maps CastCutsFM and ByteCutsFM to niche-specific presets and Watchlist Packs", () => {
  const cast = getChannelPreset({ slug: "castcutsfm", niche_category: "Podcasts & Streamers" });
  assert.ok(cast.hashtags.includes("podcastclips"));
  assert.ok(cast.hashtags.includes("modernwisdom"));
  assert.ok(!cast.hashtags.includes("podcast"));
  assert.deepEqual(cast.handles, [
    "@Flagrant",
    "@TheoVon",
    "@ChrisWilliamson",
    "@DiaryOfACEO",
    "@LexFridman",
    "@JoeRogan",
    "@Impaulsive",
  ]);

  const byte = getChannelPreset({ slug: "bytecutsfm", niche_category: "Tech, AI & Business" });
  assert.ok(byte.hashtags.includes("aitools"));
  assert.deepEqual(byte.handles, [
    "@Fireship",
    "@MattWolfe",
    "@NetworkChuck",
    "@WesRoth",
    "@GregIsenberg",
    "@Theo",
    "@YCombinator",
  ]);

  assert.equal(WATCHLIST_PACKS.length, 2);
  assert.ok(DEFAULT_EXCLUDE_INPUT.includes("bollywood"));
  assert.ok(DEFAULT_EXCLUDE_INPUT.includes("whatsapp status"));
});

test("hashtag and handle chip normalization deduplicates and sanitizes inputs", () => {
  assert.equal(normalizeHashtagChip(" #PodcastClips! "), "podcastclips");
  assert.equal(normalizeHashtagChip("a"), null);

  assert.equal(normalizeHandleChip("Fireship"), "@Fireship");
  assert.equal(normalizeHandleChip("https://www.youtube.com/@MattWolfe/shorts"), "@MattWolfe");
  assert.equal(normalizeHandleChip("https://evil.example.com/@foo"), null);

  const mergedTags = mergeChipInput(["podcastclips"], "#PodcastClips, aitools  coding", "hashtag");
  assert.deepEqual(mergedTags, ["podcastclips", "aitools", "coding"]);

  const mergedHandles = mergeChipInput(["@Fireship"], "@fireship, TheoVon", "handle");
  assert.deepEqual(mergedHandles, ["@Fireship", "@TheoVon"]);
});

test("formatting helpers handle velocity, compact views, relative age, safe URLs, and rejection breakdown", () => {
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
    formatRejectionSummary({ non_short: 4, non_english: 3, spam_hijack: 2, too_old: 1, low_views: 0 }),
    "4 non-Short / 16:9 · 3 non-English / regional · 2 hashtag spam · 1 too old"
  );
});

test("clip score tone and podcast library filtering helpers work cleanly", () => {
  assert.equal(getClipScoreTone(84.2), "ok");
  assert.equal(getClipScoreTone(66.5), "signal");
  assert.equal(getClipScoreTone(45.0), "warn");
  assert.equal(getClipScoreTone(0), "neutral");
  assert.equal(formatPodcastCategoryLabel("ai_tech"), "AI & Tech");

  const sample = [
    { name: "Modern Wisdom", handle: "@ChrisWilliamson", host: "Chris Williamson", category: "flagship" },
    { name: "Huberman Lab", handle: "@hubermanlab", host: "Andrew Huberman", category: "science" },
    { name: "All-In Podcast", handle: "@allin", host: "Chamath & Friedberg", category: "business" },
  ];
  assert.equal(filterPodcastLibrary(sample, "science", "").length, 1);
  assert.equal(filterPodcastLibrary(sample, "all", "chamath")[0].handle, "@allin");
  assert.equal(filterPodcastLibrary(sample, "flagship", "huberman").length, 0);
});
