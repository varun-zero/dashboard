import assert from "node:assert/strict";
import test from "node:test";
import {
  buildChartActivityRows,
  formatCompactViews,
  formatShortIsoDate,
  summarizeChartActivity,
} from "./channelChartHelpers";

test("formatShortIsoDate renders clean month-day ticks", () => {
  assert.equal(formatShortIsoDate("2026-11-30"), "Nov 30");
  assert.equal(formatShortIsoDate("2026-01-05"), "Jan 5");
});

test("formatCompactViews formats small, K, and M view values cleanly", () => {
  assert.equal(formatCompactViews(0), "0");
  assert.equal(formatCompactViews(850), "850");
  assert.equal(formatCompactViews(1250), "1.3K");
  assert.equal(formatCompactViews(42_000), "42K");
  assert.equal(formatCompactViews(1_500_000), "1.5M");
});

test("buildChartActivityRows sorts chronologically and generates a 30-day fallback when empty", () => {
  const empty = buildChartActivityRows([], 30, "2026-11-30");
  assert.equal(empty.length, 30);
  assert.equal(empty[0].date, "2026-11-01");
  assert.equal(empty[29].date, "2026-11-30");

  const rows = buildChartActivityRows([
    { date: "2026-11-30", views: 4200, published_count: 2 },
    { date: "2026-11-28", views: 1100, published_count: 1 },
  ]);
  assert.equal(rows[0].date, "2026-11-28");
  assert.equal(rows[0].shortDate, "Nov 28");
  assert.equal(rows[1].date, "2026-11-30");

  const stats = summarizeChartActivity(rows);
  assert.equal(stats.totalViews, 5300);
  assert.equal(stats.totalPublished, 3);
  assert.equal(stats.maxViews, 4200);
  assert.equal(stats.maxPublished, 2);
  assert.equal(stats.hasAnyData, true);
});
