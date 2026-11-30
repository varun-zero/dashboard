"""Comprehensive unit & integration tests for yt-command-center audit fixes and Shorts Discovery Engine.

Run from repository root:
    python -m unittest discover -s backend/tests -v
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

UTC = timezone.utc


class PureLogicAndAuditTests(unittest.TestCase):
    def test_rejects_old_landscape_low_view_junk_lead(self) -> None:
        from app.services.research import evaluate_and_rank_candidates, normalize_ydl_entry

        now = datetime(2026, 6, 1, tzinfo=UTC)
        five_years_ago = (now - timedelta(days=365 * 5)).strftime("%Y%m%d")
        three_days_ago = (now - timedelta(days=3)).strftime("%Y%m%d")

        junk_16_9 = normalize_ydl_entry(
            {
                "id": "junk1234567",
                "webpage_url": "https://www.youtube.com/watch?v=junk1234567",
                "title": "Podcasts & Streamers old clip",
                "uploader": "Daily Dose Of Clips",
                "view_count": 6035,
                "channel_follower_count": 1500,
                "duration": 59,
                "width": 1920,
                "height": 1080,
                "upload_date": five_years_ago,
            },
            source_mode="search",
            now_utc=now,
        )

        valid_short = normalize_ydl_entry(
            {
                "id": "good9876543",
                "webpage_url": "https://www.youtube.com/shorts/good9876543",
                "title": "Why this AI IDE replaced 4 tools #aitools #coding",
                "uploader": "ByteBuilders",
                "view_count": 420_000,
                "channel_follower_count": 40_000,
                "duration": 42,
                "width": 1080,
                "height": 1920,
                "upload_date": three_days_ago,
            },
            source_mode="hashtag",
            matched_hashtags=["aitools"],
            now_utc=now,
        )

        too_old_short = normalize_ydl_entry(
            {
                "id": "oldshort123",
                "webpage_url": "https://www.youtube.com/shorts/oldshort123",
                "title": "Old vertical short #aitools",
                "uploader": "OldClipper",
                "view_count": 300_000,
                "channel_follower_count": 10_000,
                "duration": 35,
                "width": 1080,
                "height": 1920,
                "upload_date": five_years_ago,
            },
            source_mode="hashtag",
            now_utc=now,
        )

        low_views_short = normalize_ydl_entry(
            {
                "id": "lowview1234",
                "webpage_url": "https://www.youtube.com/shorts/lowview1234",
                "title": "Low view short #aitools",
                "uploader": "TinyClipper",
                "view_count": 6035,
                "channel_follower_count": 1000,
                "duration": 38,
                "width": 1080,
                "height": 1920,
                "upload_date": three_days_ago,
            },
            source_mode="hashtag",
            now_utc=now,
        )

        ranked, rejected = evaluate_and_rank_candidates(
            [junk_16_9, valid_short, too_old_short, low_views_short],
            shorts_only=True,
            max_age_days=30,
            min_views=50_000,
            min_ratio=2.0,
            duration_band="sweet_spot",
            sort_by="velocity",
            max_results=15,
        )

        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["video_id"], "good9876543")
        self.assertTrue(ranked[0]["is_short"])
        self.assertGreater(ranked[0]["views_per_day"], 100_000)
        self.assertEqual(ranked[0]["outlier_ratio"], 10.5)
        self.assertIn("aitools", ranked[0]["hashtags"])
        self.assertIn("coding", ranked[0]["hashtags"])
        self.assertEqual(rejected.get("non_short"), 1)
        self.assertEqual(rejected.get("too_old"), 1)
        self.assertEqual(rejected.get("low_views"), 1)

    def test_validate_scan_request_blocks_empty_query_no_niche_fallback(self) -> None:
        from app.schemas import ScanRequest
        from app.services.research import validate_scan_request

        with self.assertRaises(ValueError):
            validate_scan_request(ScanRequest(channel_id=1, source_mode="search", query="   "))

        with self.assertRaises(ValueError):
            validate_scan_request(ScanRequest(channel_id=1, source_mode="hashtag", hashtags=[]))

        with self.assertRaises(ValueError):
            validate_scan_request(ScanRequest(channel_id=1, source_mode="channel_shorts", handles=[]))

        label, parsed = validate_scan_request(
            ScanRequest(channel_id=1, source_mode="hashtag", hashtags=["#Podcast", "aitools"])
        )
        self.assertEqual(label, "#podcast, #aitools")
        self.assertEqual(parsed["hashtags"], ["podcast", "aitools"])

    def test_us_english_locale_ydl_opts_and_urls(self) -> None:
        from app.services.research import (
            _base_ydl_opts,
            build_youtube_hashtag_shorts_url,
            build_youtube_search_url,
        )

        opts = _base_ydl_opts(flat=True, playlist_end=30, locale="US", english_only=True)
        self.assertEqual(opts["http_headers"]["Accept-Language"], "en-US,en;q=0.9")
        self.assertEqual(opts["http_headers"]["Cookie"], "PREF=hl=en&gl=US&f6=40000000")
        self.assertEqual(opts["extractor_args"], {"youtube": {"lang": ["en"]}})

        search_url = build_youtube_search_url("podcast debate", 30, shorts_only=True, locale="US", english_only=True)
        self.assertIn("gl=US&hl=en", search_url)

        tag_url = build_youtube_hashtag_shorts_url("podcastclips", locale="US", english_only=True)
        self.assertEqual(tag_url, "https://www.youtube.com/hashtag/podcastclips/shorts?gl=US&hl=en")

    def test_english_only_and_hashtag_spam_hijack_filtering(self) -> None:
        from app.services.research import evaluate_and_rank_candidates, normalize_ydl_entry

        now = datetime(2026, 6, 1, tzinfo=UTC)
        recent = (now - timedelta(days=2)).strftime("%Y%m%d")

        def make_short(vid: str, title: str, **extra):
            base = {
                "id": vid,
                "webpage_url": f"https://www.youtube.com/shorts/{vid}",
                "title": title,
                "uploader": extra.pop("uploader", "TierOneClips"),
                "description": extra.pop("description", ""),
                "view_count": extra.pop("view_count", 450_000),
                "channel_follower_count": extra.pop("subs", 50_000),
                "duration": 40,
                "width": 1080,
                "height": 1920,
                "upload_date": recent,
            }
            base.update(extra)
            return normalize_ydl_entry(
                base,
                source_mode="hashtag",
                matched_hashtags=["podcastclips"],
                now_utc=now,
            )

        candidates = [
            # 1. Explicit non-English language metadata
            make_short("lang_hi_001", "Amazing viral story #podcastclips", language="hi"),
            # 2. Non-Latin script (Devanagari) in title
            make_short("devanag_002", "बड़ा खुलासा पॉडकास्ट #podcastclips", language=""),
            # 3. Non-Latin script (Cyrillic) in title
            make_short("cyrillic003", "Подкаст про успех #podcastclips", language=""),
            # 4. Hinglish / regional spam token ("ke sath", "doraemon", "bacchamatbolna")
            make_short("hinglish004", "Doraemon ke sath funny scene #podcastclips", uploader="voiceoverby_clips"),
            make_short("hinglish005", "Best story aur magic #podcastclips", uploader="bacchamatbolna"),
            # 5. Hashtag-hijack spam (#podcast + #shortsfeed + #viral + #shortvideo, no podcast signal)
            make_short(
                "hijack__006",
                "Insane street magic trick #podcast #shortsfeed #viral #shortvideo",
                uploader="MagicDaily",
                description="Watch until the end! #shortsfeed #viral #shortvideo #podcast",
            ),
            # 6. Legitimate English Tier-1 podcast clip (even with "aura" and #shortsfeed #viral)
            make_short(
                "goodpod_007",
                "Chris Williamson explains why confidence aura matters in an interview #podcastclips #shortsfeed #viral",
                uploader="Modern Wisdom Clips",
                description="Full podcast episode out now.",
                language="en-US",
            ),
        ]

        ranked, rejected = evaluate_and_rank_candidates(
            candidates,
            shorts_only=True,
            max_age_days=30,
            min_views=50_000,
            min_ratio=2.0,
            duration_band="sweet_spot",
            sort_by="velocity",
            max_results=15,
            english_only=True,
            source_mode="hashtag",
            queried_hashtags=["podcastclips"],
        )

        self.assertEqual([r["video_id"] for r in ranked], ["goodpod_007"])
        self.assertEqual(rejected.get("non_english"), 5)
        self.assertEqual(rejected.get("spam_hijack"), 1)

    def test_multi_handle_watchlist_computes_per_channel_medians(self) -> None:
        from app.schemas import ScanRequest
        from app.services import research as research_mod

        recent = (datetime.now(UTC) - timedelta(days=3)).strftime("%Y%m%d")

        # Handle A (@ChrisWilliamson): median ~ 100k, one 400k (4x) outlier
        chris_flat = [
            {"id": f"cw_base_{i:02d}", "url": f"https://www.youtube.com/shorts/cw_base_{i:02d}", "title": f"Modern Wisdom Ep {i}", "view_count": 100_000, "duration": 38}
            for i in range(29)
        ] + [
            {"id": "cw_hit__01", "url": "https://www.youtube.com/shorts/cw_hit__01", "title": "Why discipline beats motivation", "view_count": 400_000, "duration": 42}
        ]

        # Handle B (@TheoVon): median ~ 200k, one 700k (3.5x) outlier
        theo_flat = [
            {"id": f"tv_base_{i:02d}", "url": f"https://www.youtube.com/shorts/tv_base_{i:02d}", "title": f"This Past Weekend {i}", "view_count": 200_000, "duration": 36}
            for i in range(29)
        ] + [
            {"id": "tv_hit__01", "url": "https://www.youtube.com/shorts/tv_hit__01", "title": "Theo Von's wildest childhood story", "view_count": 700_000, "duration": 45}
        ]

        def fake_flat(url: str, limit: int, *, locale: str = "US", english_only: bool = True):
            self.assertEqual(limit, 30)
            self.assertEqual(locale, "US")
            self.assertTrue(english_only)
            if "@ChrisWilliamson" in url:
                return chris_flat
            if "@TheoVon" in url:
                return theo_flat
            return []

        def fake_hydrate(url: str, *, locale: str = "US", english_only: bool = True):
            vid = url.rsplit("/", 1)[-1]
            if vid == "cw_hit__01":
                return {
                    "id": vid,
                    "webpage_url": url,
                    "title": "Why discipline beats motivation",
                    "uploader": "Chris Williamson",
                    "view_count": 400_000,
                    "channel_follower_count": 3_000_000,
                    "duration": 42,
                    "width": 1080,
                    "height": 1920,
                    "upload_date": recent,
                    "language": "en",
                }
            if vid == "tv_hit__01":
                return {
                    "id": vid,
                    "webpage_url": url,
                    "title": "Theo Von's wildest childhood story",
                    "uploader": "Theo Von",
                    "view_count": 700_000,
                    "channel_follower_count": 4_000_000,
                    "duration": 45,
                    "width": 1080,
                    "height": 1920,
                    "upload_date": recent,
                    "language": "en",
                }
            return None

        payload = ScanRequest(
            channel_id=1,
            source_mode="channel_shorts",
            handles=["@ChrisWilliamson", "@TheoVon"],
            upload_window="30d",
            min_views=50_000,
            min_ratio=2.0,
            duration_band="sweet_spot",
            sort_by="outlier_ratio",
            shorts_only=True,
            locale="US",
            english_only=True,
            max_results=10,
        )

        with (
            mock.patch.object(research_mod, "_extract_flat_entries", side_effect=fake_flat),
            mock.patch.object(research_mod, "_hydrate_single_candidate", side_effect=fake_hydrate),
        ):
            label, ranked, rejected, checked = research_mod.run_discovery_pipeline(payload)

        self.assertEqual(label, "@ChrisWilliamson, @TheoVon")
        self.assertEqual(checked, 2)
        self.assertEqual([r["video_id"] for r in ranked], ["cw_hit__01", "tv_hit__01"])
        self.assertEqual(ranked[0]["outlier_ratio"], 4.0)
        self.assertEqual(ranked[1]["outlier_ratio"], 3.5)
        self.assertEqual(rejected.get("low_ratio"), 58)

    def test_ssrf_protection_on_validate_youtube_url(self) -> None:
        from app.services.research import validate_youtube_url

        # Legitimate YouTube URLs pass
        self.assertEqual(
            validate_youtube_url("https://www.youtube.com/shorts/dQw4w9WgXcQ"),
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        )
        self.assertEqual(
            validate_youtube_url("https://youtu.be/dQw4w9WgXcQ"),
            "https://youtu.be/dQw4w9WgXcQ",
        )

        # SSRF / non-YouTube URLs blocked
        for malicious in [
            "http://127.0.0.1:8000/api/health",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "http://localhost:3000",
            "https://evil-youtube.com.attacker.io/shorts/abc",
            "javascript:alert(1)",
        ]:
            with self.assertRaises(ValueError, msg=f"Should have rejected {malicious}"):
                validate_youtube_url(malicious)

    def test_parse_gemini_verdict_7_line_contract(self) -> None:
        from app.routers.queue import parse_gemini_verdict

        passing = """SCORE: 9
ORIGINALITY: PASS
VISUAL_QC: PASS
VERDICT: APPROVED
TITLE: Why 90% of Devs Switched to This AI Terminal
TAGS: ai, coding, devtools, shorts
NOTES: Strong 1.2s visual hook | crisp pacing | clean safe-zone margins
"""
        parsed = parse_gemini_verdict(passing)
        self.assertEqual(parsed["gemini_score"], 9)
        self.assertEqual(parsed["gemini_verdict"], "approved")
        self.assertTrue(parsed["originality_pass"])
        self.assertTrue(parsed["visual_qc_pass"])
        self.assertEqual(parsed["title"], "Why 90% of Devs Switched to This AI Terminal")
        self.assertEqual(parsed["tags"], ["ai", "coding", "devtools", "shorts"])
        self.assertIn("Strong 1.2s visual hook | crisp pacing", parsed["gemini_notes"])

        # VISUAL_QC FAIL overrides APPROVED -> revise
        visual_fail = """**SCORE:** 7/10
**ORIGINALITY:** PASS
**VISUAL_QC:** FAIL - captions overlap bottom 35% red danger zone
**VERDICT:** APPROVED
**TITLE:** Fast Hook Title
**TAGS:** podcast, clips
**NOTES:** Good audio | fix caption y-offset
"""
        parsed_fail = parse_gemini_verdict(visual_fail)
        self.assertEqual(parsed_fail["gemini_score"], 7)
        self.assertEqual(parsed_fail["gemini_verdict"], "revise")
        self.assertFalse(parsed_fail["visual_qc_pass"])
        self.assertIn("VISUAL_QC FAIL", parsed_fail["gemini_notes"])
        self.assertIn("captions overlap bottom 35%", parsed_fail["gemini_notes"])

        # ORIGINALITY FAIL also forces revise
        orig_fail = """SCORE: 5
ORIGINALITY: FAIL
VISUAL_QC: PASS
VERDICT: APPROVED
TITLE: Reupload
TAGS: clip
NOTES: Raw unedited reupload
"""
        parsed_orig = parse_gemini_verdict(orig_fail)
        self.assertEqual(parsed_orig["gemini_verdict"], "revise")
        self.assertFalse(parsed_orig["originality_pass"])
        self.assertIn("ORIGINALITY FAIL", parsed_orig["gemini_notes"])

    def test_editor_safe_zone_constants_in_sync(self) -> None:
        hf_src = (ROOT / "editor/pipeline/hyperframes_engine.py").read_text(encoding="utf-8")
        cs_src = (ROOT / "editor/pipeline/contact_sheet.py").read_text(encoding="utf-8")
        rm_src = (ROOT / "editor/remotion/src/constants.ts").read_text(encoding="utf-8")
        kc_src = (ROOT / "editor/remotion/src/components/KineticCaptions.tsx").read_text(encoding="utf-8")
        sm_src = (ROOT / "editor/remotion/src/compositions/ShortMaster.tsx").read_text(encoding="utf-8")

        self.assertIn("SAFE_TOP = 288", hf_src)
        self.assertIn("SAFE_BOTTOM = 672", hf_src)
        self.assertIn("SAFE_LEFT = 48", hf_src)
        self.assertIn("SAFE_RIGHT = 192", hf_src)

        self.assertIn("SAFE_TOP_PX = 288", cs_src)
        self.assertIn("SAFE_BOTTOM_PX = 672", cs_src)
        self.assertIn("SAFE_LEFT_PX = 48", cs_src)
        self.assertIn("SAFE_RIGHT_PX = 192", cs_src)

        self.assertIn("top: 288", rm_src)
        self.assertIn("bottom: 672", rm_src)
        self.assertIn("left: 48", rm_src)
        self.assertIn("right: 192", rm_src)

        self.assertNotIn("SAFE_ZONE.bottom - 40", kc_src)
        self.assertIn("props.show_safe_zone", sm_src)

    def test_path_confinement_rejects_traversal(self) -> None:
        from fastapi import HTTPException
        from app.routers.queue import _assert_confined_media_path

        with self.assertRaises(HTTPException) as ctx:
            _assert_confined_media_path("/etc/passwd")
        self.assertEqual(ctx.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx2:
            _assert_confined_media_path("../../credentials/client_secrets.json")
        self.assertEqual(ctx2.exception.status_code, 400)

    def test_token_path_slug_sanitization(self) -> None:
        from app.services.youtube_auth import get_token_path

        p = get_token_path("castcutsfm")
        self.assertEqual(p.name, "token_castcutsfm.json")
        with self.assertRaises(ValueError):
            get_token_path("../evil")


class SqliteMigrationAndApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "legacy_yt_command_center.db"

        # Build a realistic pre-migration legacy SQLite DB with existing seeded channels & 1 old lead
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(120) NOT NULL,
                slug VARCHAR(64) NOT NULL UNIQUE,
                niche_category VARCHAR(120) DEFAULT '',
                youtube_channel_id VARCHAR(64),
                target_daily_uploads INTEGER DEFAULT 1,
                slot_1_time VARCHAR(8) DEFAULT '09:00',
                slot_2_time VARCHAR(8) DEFAULT '20:00',
                timezone VARCHAR(64) DEFAULT 'America/New_York',
                gemini_rulebook TEXT DEFAULT '',
                token_file_path VARCHAR(500),
                is_authenticated BOOLEAN DEFAULT 0,
                created_at DATETIME
            );
            CREATE TABLE outlier_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                platform VARCHAR(32) DEFAULT 'youtube_shorts',
                source_url VARCHAR(500) NOT NULL UNIQUE,
                source_title VARCHAR(300) DEFAULT '',
                creator_name VARCHAR(120) DEFAULT '',
                creator_subscribers INTEGER DEFAULT 0,
                views INTEGER DEFAULT 0,
                outlier_ratio FLOAT DEFAULT 0.0,
                duration_sec INTEGER DEFAULT 0,
                transcript_or_notes TEXT DEFAULT '',
                hook_breakdown TEXT DEFAULT '',
                status VARCHAR(24) DEFAULT 'new',
                discovered_at DATETIME
            );
            INSERT INTO channels (name, slug, niche_category, token_file_path, is_authenticated)
            VALUES
                ('CastCutsFM', 'castcutsfm', 'Podcasts & Streamers', 'credentials/token_castcutsfm.json', 1),
                ('ByteCutsFM', 'bytecutsfm', 'Tech, AI & Business', 'credentials/token_bytecutsfm.json', 1);
            INSERT INTO outlier_leads (channel_id, source_url, source_title, creator_name, views, outlier_ratio, duration_sec, status)
            VALUES (1, 'https://www.youtube.com/watch?v=abc12345678', 'Old 5-year 16:9 clip', 'Daily Dose Of Clips', 6035, 3.2, 59, 'new');
            """
        )
        conn.commit()
        conn.close()

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_additive_migration_preserves_channels_and_sets_wal_pragmas(self) -> None:
        from sqlalchemy import create_engine, event, text
        from app.database import run_migrations, set_sqlite_pragma

        test_engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        event.listen(test_engine, "connect", set_sqlite_pragma)

        with mock.patch("app.database.engine", test_engine):
            # Run twice to verify full idempotency
            run_migrations()
            run_migrations()

        with test_engine.connect() as conn:
            journal = conn.execute(text("PRAGMA journal_mode")).scalar()
            busy = conn.execute(text("PRAGMA busy_timeout")).scalar()
            sync = conn.execute(text("PRAGMA synchronous")).scalar()
            self.assertEqual(str(journal).lower(), "wal")
            self.assertEqual(int(busy), 30000)
            self.assertEqual(int(sync), 1)  # NORMAL = 1

            # Existing channels & OAuth token paths untouched
            chans = conn.execute(
                text("SELECT slug, token_file_path, is_authenticated FROM channels ORDER BY id")
            ).fetchall()
            self.assertEqual(
                chans,
                [
                    ("castcutsfm", "credentials/token_castcutsfm.json", 1),
                    ("bytecutsfm", "credentials/token_bytecutsfm.json", 1),
                ],
            )

            # New additive columns exist & video_id backfilled
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(outlier_leads)")).fetchall()}
            for expected in (
                "video_id",
                "upload_date",
                "views_per_day",
                "hashtags_json",
                "source_mode",
                "thumbnail_url",
                "is_short",
                "width",
                "height",
            ):
                self.assertIn(expected, cols)

            backfilled_vid = conn.execute(text("SELECT video_id FROM outlier_leads WHERE id = 1")).scalar()
            self.assertEqual(backfilled_vid, "abc12345678")

        test_engine.dispose()

    def test_health_stays_responsive_during_background_scan(self) -> None:
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker
        from app import database as db_mod
        from app.services import research as research_mod
        from app.main import app

        test_engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        event.listen(test_engine, "connect", db_mod.set_sqlite_pragma)
        TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

        def slow_fake_pipeline(payload, *, existing_video_ids=None, on_progress=None):
            if on_progress:
                on_progress("Scanning #podcast", 1, 2, 0)
            time.sleep(0.35)
            if on_progress:
                on_progress("Scanning #podcast", 2, 2, 1)
            return (
                "#podcast",
                [
                    {
                        "platform": "youtube_shorts",
                        "source_url": "https://www.youtube.com/shorts/fastShort99",
                        "video_id": "fastShort99",
                        "source_title": "Viral Podcast Clip #podcast",
                        "creator_name": "CastHighlight",
                        "creator_subscribers": 50_000,
                        "views": 350_000,
                        "views_per_day": 116_666.7,
                        "outlier_ratio": 7.0,
                        "duration_sec": 38,
                        "upload_date": datetime.now(UTC).strftime("%Y-%m-%d"),
                        "hashtags": ["podcast"],
                        "hashtags_json": json.dumps(["podcast"]),
                        "source_mode": "hashtag",
                        "thumbnail_url": "https://i.ytimg.com/vi/fastShort99/hqdefault.jpg",
                        "is_short": True,
                        "width": 1080,
                        "height": 1920,
                        "transcript_or_notes": "",
                    }
                ],
                {"non_short": 3},
                2,
            )

        def override_get_db():
            db = TestSession()
            try:
                yield db
            finally:
                db.close()

        from app import main as main_mod
        from app.routers import research as research_router
        app.dependency_overrides[db_mod.get_db] = override_get_db
        try:
            with (
                mock.patch.object(db_mod, "engine", test_engine),
                mock.patch.object(db_mod, "SessionLocal", TestSession),
                mock.patch.object(main_mod, "SessionLocal", TestSession),
                mock.patch.object(research_router, "SessionLocal", TestSession),
                mock.patch.object(research_mod, "SessionLocal", TestSession),
                mock.patch.object(research_mod, "run_discovery_pipeline", side_effect=slow_fake_pipeline),
            ):
                db_mod.run_migrations()
                with TestClient(app) as client:
                    # 1. Start non-blocking scan (202 Accepted)
                    resp = client.post(
                        "/api/research/scans",
                        json={
                            "channel_id": 1,
                            "source_mode": "hashtag",
                            "hashtags": ["podcast"],
                            "upload_window": "30d",
                            "min_views": 50000,
                            "min_ratio": 2.0,
                            "duration_band": "sweet_spot",
                            "sort_by": "velocity",
                            "shorts_only": True,
                            "max_results": 10,
                        },
                    )
                    self.assertEqual(resp.status_code, 202)
                    scan_id = resp.json()["scan_id"]

                    # 2. /api/health returns immediately while scan thread is sleeping
                    t0 = time.monotonic()
                    h = client.get("/api/health")
                    elapsed = time.monotonic() - t0
                    self.assertEqual(h.status_code, 200)
                    self.assertTrue(h.json()["ok"])
                    self.assertLess(elapsed, 0.25)

                    # 3. Poll until completion
                    deadline = time.monotonic() + 3.0
                    job = None
                    while time.monotonic() < deadline:
                        poll = client.get(f"/api/research/scans/{scan_id}")
                        self.assertEqual(poll.status_code, 200)
                        job = poll.json()
                        if job["status"] in ("completed", "failed"):
                            break
                        time.sleep(0.05)

                    self.assertIsNotNone(job)
                    self.assertEqual(job["status"], "completed")
                    self.assertEqual(job["created"], 1)
                    self.assertEqual(job["rejected_breakdown"], {"non_short": 3})

                    # 4. Verify blank search returns 422 (no silent fallback)
                    blank_resp = client.post(
                        "/api/research/scans",
                        json={"channel_id": 1, "source_mode": "search", "query": "   "},
                    )
                    self.assertEqual(blank_resp.status_code, 422)

                    # 5. Verify bulk dismiss cleans up legacy leads
                    bulk = client.post(
                        "/api/research/leads/bulk-dismiss",
                        json={"channel_id": 1, "max_views": 10000},
                    )
                    self.assertEqual(bulk.status_code, 200)
                    self.assertEqual(bulk.json()["count"], 1)
        finally:
            app.dependency_overrides.clear()
            test_engine.dispose()


if __name__ == "__main__":
    unittest.main()
