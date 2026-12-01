"""Comprehensive unit & integration tests for Memory Loop, Day-3 Post-Mortem,
Hook Remixer, Caption Guard, Anti-AI-Slop Linter, and Custom SFX Mixer.

Run from repository root:
    python3 -m unittest discover -s backend/tests -v
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

UTC = timezone.utc


def _make_temp_engine(db_path: Path):
    eng = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    return eng


class MigrationAndMemoryIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_memory.db"
        self.engine = _make_temp_engine(self.db_path)

        from app.database import get_db, run_migrations
        from app.main import app
        from app.models import Channel

        run_migrations(bind_engine=self.engine)
        self.Session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        # Patch SessionLocal in routers that open short-lived sessions directly.
        from app import database as db_mod
        from app.routers import queue as queue_router

        self._orig_db_session = db_mod.SessionLocal
        self._orig_queue_session = queue_router.SessionLocal
        db_mod.SessionLocal = self.Session
        queue_router.SessionLocal = self.Session

        def _override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db
        self.app = app
        self.client = TestClient(app)

        db = self.Session()
        try:
            c1 = Channel(
                name="CastCutsFM",
                slug="castcutsfm",
                niche_category="Podcasts & Streamers",
                token_file_path="credentials/castcutsfm_token.json",
                is_authenticated=True,
            )
            c2 = Channel(
                name="ByteCutsFM",
                slug="bytecutsfm",
                niche_category="Tech & AI",
                token_file_path="credentials/bytecutsfm_token.json",
                is_authenticated=True,
            )
            db.add_all([c1, c2])
            db.commit()
            db.refresh(c1)
            db.refresh(c2)
            self.cast_id = c1.id
            self.byte_id = c2.id
        finally:
            db.close()

    def tearDown(self) -> None:
        from app import database as db_mod
        from app.routers import queue as queue_router

        self.app.dependency_overrides.clear()
        db_mod.SessionLocal = self._orig_db_session
        queue_router.SessionLocal = self._orig_queue_session
        self.engine.dispose()
        self._tmp.cleanup()

    def test_idempotent_additive_migrations_preserve_legacy_channels_and_tokens(self) -> None:
        from app.database import run_migrations

        legacy_db = Path(self._tmp.name) / "legacy.db"
        conn = sqlite3.connect(legacy_db)
        conn.executescript(
            """
            CREATE TABLE channels (
                id INTEGER PRIMARY KEY,
                name VARCHAR(120),
                slug VARCHAR(80) UNIQUE,
                niche_category VARCHAR(80),
                youtube_channel_id VARCHAR(64),
                target_daily_uploads INTEGER DEFAULT 1,
                slot_1_time VARCHAR(5) DEFAULT '09:00',
                slot_2_time VARCHAR(5) DEFAULT '20:00',
                timezone VARCHAR(64) DEFAULT 'America/New_York',
                gemini_rulebook TEXT DEFAULT '',
                token_file_path VARCHAR(255),
                is_authenticated BOOLEAN DEFAULT 0,
                created_at DATETIME
            );
            CREATE TABLE outlier_leads (
                id INTEGER PRIMARY KEY,
                channel_id INTEGER,
                platform VARCHAR(32),
                source_url VARCHAR(500) UNIQUE,
                source_title VARCHAR(300),
                creator_name VARCHAR(120),
                creator_subscribers INTEGER,
                views INTEGER,
                outlier_ratio FLOAT,
                duration_sec INTEGER,
                transcript_or_notes TEXT,
                hook_breakdown TEXT,
                status VARCHAR(32),
                discovered_at DATETIME
            );
            CREATE TABLE clips_queue (
                id INTEGER PRIMARY KEY,
                channel_id INTEGER,
                lead_id INTEGER,
                local_file_path VARCHAR(500),
                thumbnail_path VARCHAR(500),
                title VARCHAR(100),
                description TEXT,
                tags_json TEXT,
                category_id VARCHAR(10),
                privacy_status VARCHAR(20),
                scheduled_publish_at VARCHAR(64),
                gemini_score INTEGER,
                gemini_verdict VARCHAR(20),
                gemini_notes TEXT,
                status VARCHAR(32),
                youtube_video_id VARCHAR(64),
                error_log TEXT,
                created_at DATETIME,
                published_at DATETIME
            );
            INSERT INTO channels (id, name, slug, niche_category, token_file_path, is_authenticated)
            VALUES (1, 'CastCutsFM', 'castcutsfm', 'Podcasts', 'credentials/cast.json', 1),
                   (2, 'ByteCutsFM', 'bytecutsfm', 'Tech & AI', 'credentials/byte.json', 1);
            """
        )
        conn.commit()
        conn.close()

        eng = _make_temp_engine(legacy_db)
        try:
            first = run_migrations(bind_engine=eng)
            second = run_migrations(bind_engine=eng)
            self.assertGreater(first["added_columns"], 0)
            self.assertEqual(second["added_columns"], 0)

            check = sqlite3.connect(legacy_db)
            tables = {
                row[0]
                for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            self.assertTrue({"hook_bank", "content_map", "channel_lessons"}.issubset(tables))

            clip_cols = {
                row[1] for row in check.execute("PRAGMA table_info(clips_queue)").fetchall()
            }
            self.assertTrue(
                {"postmortem_status", "times_normal", "hook_shape", "engine_used", "parent_clip_id"}.issubset(
                    clip_cols
                )
            )

            channels = check.execute(
                "SELECT slug, token_file_path, is_authenticated FROM channels ORDER BY id"
            ).fetchall()
            self.assertEqual(
                channels,
                [
                    ("castcutsfm", "credentials/cast.json", 1),
                    ("bytecutsfm", "credentials/byte.json", 1),
                ],
            )
            check.close()
        finally:
            eng.dispose()

    def test_memory_crud_lead_promote_autocapture_and_gemini_injection(self) -> None:
        from app.models import OutlierLead
        from app.routers.queue import parse_gemini_verdict

        db = self.Session()
        try:
            lead = OutlierLead(
                channel_id=self.byte_id,
                source_url="https://www.youtube.com/shorts/abcDEF12345",
                video_id="abcDEF12345",
                source_title="This $200 GPU beat a $4,000 server",
                creator_name="ByteBench",
                views=250_000,
                outlier_ratio=5.2,
                duration_sec=34,
                hashtags_json='["#localai", "#shorts"]',
                transcript_or_notes="This $200 GPU beat a $4,000 server on local Llama 3.\nHere is how.",
                hook_breakdown="benchmark shock + hardware constraint",
                status="new",
            )
            db.add(lead)
            db.commit()
            db.refresh(lead)
            lead_id = lead.id
        finally:
            db.close()

        # 1. Lead promotion auto-captures ContentMap (in_progress) + HookBank verbatim line
        promo = self.client.post(f"/api/research/leads/{lead_id}/promote")
        self.assertEqual(promo.status_code, 200)
        clip_id = promo.json()["id"]
        self.assertIsNotNone(clip_id)

        # Add 2 more hooks to verify top_hook_shapes grouping + case-insensitive topic upsert
        for line, shape, ratio in [
            ("Why 8GB VRAM is enough for Qwen 3.", "benchmark shock + hardware constraint", 4.1),
            ("Stop paying $200/month for API tokens.", "cost shock + local alternative", 3.4),
        ]:
            r = self.client.post(
                "/api/memory/hooks",
                json={
                    "channel_id": self.byte_id,
                    "first_spoken_line": line,
                    "on_screen_hook": line[:60],
                    "hook_shape": shape,
                    "format_type": "explainer",
                    "views": 100_000,
                    "outlier_ratio": ratio,
                },
            )
            self.assertEqual(r.status_code, 201)

        # Upsert topic with different casing -> must update existing row, not duplicate
        t_res = self.client.post(
            "/api/memory/topics",
            json={
                "channel_id": self.byte_id,
                "theme": "Local AI",
                "topic": "  this $200 gpu beat a $4,000 server  ",
                "status": "made_by_you",
                "recommended_engine": "hyperframes",
            },
        )
        self.assertEqual(t_res.status_code, 201)

        # 2. Lessons: pending, approved, rejected -> ONLY approved injected into Gemini packet!
        l_pending = self.client.post(
            "/api/memory/lessons",
            json={
                "channel_id": self.byte_id,
                "lesson_text": "PENDING_SECRET_RULE: Never show terminals before 5s.",
                "evidence_clip_ids": [clip_id],
            },
        ).json()
        self.assertEqual(l_pending["status"], "pending_approval")
        self.assertEqual(l_pending["confidence"], "hunch")

        l_approved = self.client.post(
            "/api/memory/lessons",
            json={
                "channel_id": self.byte_id,
                "lesson_text": "When we anchor hooks with exact VRAM numbers, views jumped 2.4x. Next: cite GPU VRAM in first 2s.",
                "evidence_clip_ids": [clip_id, clip_id + 99],
            },
        ).json()
        self.assertEqual(l_approved["confidence"], "validated")
        app_res = self.client.post(f"/api/memory/lessons/{l_approved['id']}/approve")
        self.assertEqual(app_res.status_code, 200)
        self.assertEqual(app_res.json()["status"], "approved")

        l_rejected = self.client.post(
            "/api/memory/lessons",
            json={
                "channel_id": self.byte_id,
                "lesson_text": "REJECTED_RULE: Add 10 transitions per clip.",
                "evidence_clip_ids": [clip_id],
            },
        ).json()
        rej_res = self.client.post(f"/api/memory/lessons/{l_rejected['id']}/reject")
        self.assertEqual(rej_res.status_code, 200)
        self.assertEqual(rej_res.json()["status"], "rejected")

        # 3. Verify summary endpoint
        summary = self.client.get(f"/api/memory/{self.byte_id}/summary").json()
        self.assertEqual(summary["hook_bank_total"], 3)
        self.assertEqual(
            summary["top_hook_shapes"][0]["hook_shape"],
            "benchmark shock + hardware constraint",
        )
        self.assertEqual(summary["top_hook_shapes"][0]["count"], 2)
        self.assertEqual(len(summary["lessons_pending"]), 1)
        self.assertEqual(len(summary["lessons_approved"]), 1)
        self.assertEqual(summary["lessons_rejected_count"], 1)
        # Verify exact verbatim spoken line preserved
        spoken_lines = [h["first_spoken_line"] for h in summary["hook_bank"]]
        self.assertIn("This $200 GPU beat a $4,000 server on local Llama 3.", spoken_lines)

        # 4. Verify Gemini Check Packet injects approved lessons + top hook shapes + UNBACKED_CLAIM,
        #    and NEVER injects pending or rejected lessons!
        packet_res = self.client.get(f"/api/queue/clips/{clip_id}/gemini-packet")
        self.assertEqual(packet_res.status_code, 200)
        packet = packet_res.json()["packet"]
        self.assertIn("CHANNEL APPROVED LESSONS (ACTIVE RULES):", packet)
        self.assertIn("PROVEN HOOK SHAPES (PATTERNS SO FAR):", packet)
        self.assertIn("anchor hooks with exact VRAM numbers", packet)
        self.assertIn("benchmark shock + hardware constraint", packet)
        self.assertIn("UNBACKED_CLAIM", packet)
        self.assertNotIn("PENDING_SECRET_RULE", packet)
        self.assertNotIn("REJECTED_RULE", packet)

        # 5. Verify 7-line Gemini verdict parser remains 100% intact
        parsed = parse_gemini_verdict(
            "SCORE: 9\n"
            "ORIGINALITY: PASS\n"
            "VISUAL_QC: PASS\n"
            "VERDICT: APPROVED\n"
            "TITLE: $200 GPU vs $4,000 Server\n"
            "TAGS: localai, gpu, shorts\n"
            "NOTES: Strong hook | clean framing\n"
        )
        self.assertEqual(parsed["gemini_score"], 9)
        self.assertEqual(parsed["gemini_verdict"], "approved")
        self.assertEqual(parsed["title"], "$200 GPU vs $4,000 Server")
        self.assertEqual(parsed["tags"], ["localai", "gpu", "shorts"])

    def test_day3_postmortem_median_math_hit_autolog_and_flop_packet(self) -> None:
        from app.models import ClipQueue

        now = datetime.now(UTC)
        db = self.Session()
        try:
            # 3 mature baseline clips (~10,000 median views)
            for idx, (views, apv, shares) in enumerate(
                [(9_000, 74.0, 20), (10_000, 78.0, 25), (11_000, 81.0, 30)],
                start=1,
            ):
                db.add(
                    ClipQueue(
                        channel_id=self.cast_id,
                        title=f"Baseline Clip {idx}",
                        status="published",
                        postmortem_status="neutral",
                        times_normal=1.0,
                        hook_shape="conflict question",
                        engine_used="remotion",
                        clip_views=views,
                        clip_apv_pct=apv,
                        clip_shares=shares,
                        clip_likes=400,
                        clip_duration_sec=32.0,
                        published_at=now - timedelta(days=10 - idx),
                    )
                )

            # Young clip (< 72h) MUST be excluded from median & pending evaluation
            young = ClipQueue(
                channel_id=self.cast_id,
                title="Too Young 1M Outlier",
                status="published",
                postmortem_status="pending",
                clip_views=1_000_000,
                clip_apv_pct=95.0,
                clip_shares=10_000,
                clip_likes=50_000,
                clip_duration_sec=28.0,
                published_at=now - timedelta(hours=24),
            )
            # Mature HIT (>= 2.0x median)
            hit_clip = ClipQueue(
                channel_id=self.cast_id,
                title="He Walked Out Live On Air",
                status="published",
                postmortem_status="pending",
                hook_shape="big dollar amount + unlikely twist",
                engine_used="remotion",
                clip_views=28_000,
                clip_apv_pct=88.0,
                clip_shares=120,
                clip_likes=1_400,
                clip_duration_sec=29.0,
                youtube_video_id="hitVid12345",
                published_at=now - timedelta(hours=96),
            )
            # Mature FLOP (<= 0.5x median when median >= 500)
            flop_clip = ClipQueue(
                channel_id=self.cast_id,
                title="Slow 55s Intro Ramble",
                status="published",
                postmortem_status="pending",
                hook_shape="generic intro",
                engine_used="hyperframes",
                clip_views=3_000,
                clip_apv_pct=42.0,
                clip_shares=3,
                clip_likes=40,
                clip_duration_sec=55.0,
                published_at=now - timedelta(hours=100),
            )
            db.add_all([young, hit_clip, flop_clip])
            db.commit()
            young_id, hit_id, flop_id = young.id, hit_clip.id, flop_clip.id
        finally:
            db.close()

        run_res = self.client.post(f"/api/analytics/{self.cast_id}/run-postmortem", json={})
        self.assertEqual(run_res.status_code, 200)
        body = run_res.json()

        # Median over the 5 mature clips [3000, 9000, 10000, 11000, 28000] == 10000
        self.assertEqual(body["baseline"]["median_views"], 10000.0)
        self.assertEqual(body["baseline"]["sample_size"], 5)
        self.assertFalse(body["baseline"]["building_baseline"])
        self.assertEqual(body["evaluated_count"], 2)
        self.assertEqual(body["hits_count"], 1)
        self.assertEqual(body["flops_count"], 1)

        by_id = {r["clip_id"]: r for r in body["results"]}
        self.assertNotIn(young_id, by_id)
        self.assertEqual(by_id[hit_id]["postmortem_status"], "hit")
        self.assertGreaterEqual(by_id[hit_id]["times_normal"], 2.0)
        self.assertIsNotNone(by_id[hit_id]["auto_logged_hook_id"])
        self.assertIn("VARIANT B (Number-First)", by_id[hit_id]["remix_prompt"])
        self.assertIn("remix-hook", by_id[hit_id]["remix_prompt"])

        self.assertEqual(by_id[flop_id]["postmortem_status"], "flop")
        self.assertLessEqual(by_id[flop_id]["times_normal"], 0.5)
        self.assertIn("TOP", by_id[flop_id]["lesson_draft_packet"])
        self.assertTrue(by_id[flop_id]["suggested_lesson_text"].startswith("When we "))

        # Verify hit was auto-logged into hook_bank with is_own_hit=True,
        # and NO lesson was auto-approved!
        mem = self.client.get(f"/api/memory/{self.cast_id}/summary").json()
        own_hits = [h for h in mem["hook_bank"] if h["is_own_hit"]]
        self.assertEqual(len(own_hits), 1)
        self.assertEqual(own_hits[0]["clip_id"], hit_id)
        self.assertEqual(len(mem["lessons_approved"]), 0)

    def test_channel_activity_30_day_series(self) -> None:
        from app.models import ClipQueue, DailyMetric

        now = datetime.now(UTC)
        today_str = now.date().isoformat()
        two_days_ago = (now - timedelta(days=2)).date().isoformat()

        db = self.Session()
        try:
            db.add(DailyMetric(channel_id=self.byte_id, date=today_str, views=12_500))
            db.add(DailyMetric(channel_id=self.byte_id, date=two_days_ago, views=4_200))
            db.add(
                ClipQueue(
                    channel_id=self.byte_id,
                    title="Short A",
                    status="published",
                    clip_views=3_000,
                    published_at=now,
                )
            )
            db.add(
                ClipQueue(
                    channel_id=self.byte_id,
                    title="Short B",
                    status="published",
                    clip_views=1_500,
                    published_at=now,
                )
            )
            db.add(
                ClipQueue(
                    channel_id=self.byte_id,
                    title="Short C (no daily metric fallback)",
                    status="published",
                    clip_views=2_100,
                    published_at=now - timedelta(days=5),
                )
            )
            db.commit()
        finally:
            db.close()

        growth_res = self.client.get(f"/api/analytics/channel-growth/{self.byte_id}")
        self.assertEqual(growth_res.status_code, 200)
        growth_payload = growth_res.json()
        self.assertEqual(growth_payload["channel_id"], self.byte_id)
        self.assertEqual(growth_payload["days"], 30)
        self.assertEqual(len(growth_payload["points"]), 30)
        self.assertEqual(growth_payload["total_published"], 3)
        self.assertEqual(growth_payload["total_views"], 12_500 + 4_200 + 2_100)

        by_date = {p["date"]: p for p in growth_payload["points"]}
        self.assertEqual(by_date[today_str]["views"], 12_500)
        self.assertEqual(by_date[today_str]["published_count"], 2)
        self.assertEqual(by_date[two_days_ago]["views"], 4_200)
        self.assertEqual(by_date[two_days_ago]["published_count"], 0)

        # Backwards-compatible alias returns the exact same 30-day series
        legacy_res = self.client.get(f"/api/analytics/{self.byte_id}/activity?days=30")
        self.assertEqual(legacy_res.status_code, 200)
        self.assertEqual(legacy_res.json(), growth_payload)

        # Validation & not-found handling
        self.assertEqual(self.client.get("/api/analytics/channel-growth/999999").status_code, 404)
        self.assertEqual(self.client.get("/api/analytics/channel-growth/0").status_code, 422)

    def test_day3_postmortem_skips_unsynced_zero_view_clips_and_presyncs_when_authenticated(self) -> None:
        from app.models import ClipQueue
        from app.routers import analytics as analytics_router

        now = datetime.now(UTC)
        db = self.Session()
        try:
            for idx, views in enumerate((9_000, 10_000, 11_000), start=1):
                db.add(
                    ClipQueue(
                        channel_id=self.cast_id,
                        title=f"Base {idx}",
                        status="published",
                        postmortem_status="neutral",
                        clip_views=views,
                        clip_apv_pct=78.0,
                        published_at=now - timedelta(days=8 - idx),
                    )
                )
            unsynced = ClipQueue(
                channel_id=self.cast_id,
                title="Unsynced Mature Short",
                status="published",
                postmortem_status="pending",
                youtube_video_id="unsyncedVid99",
                clip_views=0,
                clip_apv_pct=0.0,
                clip_shares=0,
                clip_likes=0,
                published_at=now - timedelta(hours=90),
            )
            db.add(unsynced)
            db.commit()
            unsynced_id = unsynced.id
        finally:
            db.close()

        # 1. Without a token on disk (offline/no sync), unsynced 0-view clip MUST NOT be marked flop.
        res_offline = self.client.post(f"/api/analytics/{self.cast_id}/run-postmortem", json={})
        self.assertEqual(res_offline.status_code, 200)
        body_offline = res_offline.json()
        self.assertEqual(body_offline["evaluated_count"], 0)
        self.assertEqual(body_offline["flops_count"], 0)

        db = self.Session()
        try:
            still_pending = db.get(ClipQueue, unsynced_id)
            self.assertEqual(still_pending.postmortem_status, "pending")
        finally:
            db.close()

        # 2. When a token exists, run-postmortem auto-syncs fresh per-video views BEFORE classifying.
        fake_token = Path(self._tmp.name) / "castcutsfm_token.json"
        fake_token.write_text("{}", encoding="utf-8")
        with (
            patch.object(analytics_router, "get_token_path", return_value=fake_token),
            patch.object(
                analytics_router,
                "fetch_recent_analytics",
                return_value={"daily_rows": [], "tier1_geo_share_pct": 82.0},
            ),
            patch.object(
                analytics_router,
                "fetch_video_metrics",
                return_value={
                    "unsyncedVid99": {
                        "views": 25_000,
                        "likes": 900,
                        "shares": 85,
                        "apv_pct": 89.5,
                    }
                },
            ),
        ):
            res_synced = self.client.post(f"/api/analytics/{self.cast_id}/run-postmortem", json={})
        self.assertEqual(res_synced.status_code, 200)
        body_synced = res_synced.json()
        self.assertEqual(body_synced["evaluated_count"], 1)
        self.assertEqual(body_synced["hits_count"], 1)
        self.assertEqual(body_synced["results"][0]["clip_id"], unsynced_id)
        self.assertEqual(body_synced["results"][0]["views"], 25_000)

    def test_attach_local_file_deduplicates_promoted_lead_row_and_links_variant(self) -> None:
        from app.models import ClipQueue, OutlierLead
        from app.routers import queue as queue_router

        db = self.Session()
        try:
            lead = OutlierLead(
                channel_id=self.cast_id,
                source_url="https://www.youtube.com/shorts/dedupeVid01",
                video_id="dedupeVid01",
                source_title="Why Couples Argue About Money",
                creator_name="Chris Williamson",
                views=180_000,
                outlier_ratio=4.4,
                duration_sec=32,
                transcript_or_notes="Real promoted notes",
                hook_breakdown="direct claim",
                status="new",
            )
            db.add(lead)
            db.commit()
            db.refresh(lead)
            lead_id = lead.id
        finally:
            db.close()

        # Promote creates 1 unattached ClipQueue row for (cast_id, lead_id)
        promo = self.client.post(f"/api/research/leads/{lead_id}/promote")
        self.assertEqual(promo.status_code, 200)
        promoted_clip_id = promo.json()["id"]

        ready_dir = Path(self._tmp.name) / "ready_edits"
        ready_dir.mkdir(parents=True, exist_ok=True)
        base_mp4 = ready_dir / f"castcutsfm_{lead_id}.mp4"
        base_mp4.write_bytes(b"fake-mp4-bytes")
        variant_mp4 = ready_dir / f"castcutsfm_{lead_id}_vB.mp4"
        variant_mp4.write_bytes(b"fake-variant-bytes")

        with patch.object(queue_router, "_ready_dir", return_value=ready_dir):
            # Attaching <slug>_<lead_id>.mp4 updates the promoted row instead of creating a duplicate!
            attach_res = self.client.post(
                "/api/queue/attach",
                json={"channel_id": self.cast_id, "file_name": base_mp4.name},
            )
            self.assertEqual(attach_res.status_code, 201)
            attached = attach_res.json()
            self.assertEqual(attached["id"], promoted_clip_id)
            self.assertEqual(attached["lead_id"], lead_id)
            self.assertEqual(Path(attached["local_file_path"]).name, base_mp4.name)
            self.assertEqual(attached["status"], "ready_for_gemini")

            # Attaching a remix variant <slug>_<lead_id>_vB.mp4 creates a child row linked to lead + parent!
            variant_res = self.client.post(
                "/api/queue/attach",
                json={"channel_id": self.cast_id, "file_name": variant_mp4.name},
            )
            self.assertEqual(variant_res.status_code, 201)
            variant = variant_res.json()
            self.assertNotEqual(variant["id"], promoted_clip_id)
            self.assertEqual(variant["lead_id"], lead_id)
            self.assertEqual(variant["parent_clip_id"], promoted_clip_id)

        db = self.Session()
        try:
            all_rows = db.query(ClipQueue).filter(ClipQueue.channel_id == self.cast_id).all()
            self.assertEqual(len(all_rows), 2)
        finally:
            db.close()


class EditorCraftAndRemixerTests(unittest.TestCase):
    def test_caption_chunker_no_hanging_connectors_and_min_hold(self) -> None:
        from editor.pipeline.caption_chunker import HANGING_CONNECTORS, chunk_captions
        from editor.pipeline.spec_schema import WordTimestamp

        words = [
            WordTimestamp(word="He", start=0.0, end=0.18),
            WordTimestamp(word="bought", start=0.20, end=0.40),
            WordTimestamp(word="the", start=0.42, end=0.52),
            WordTimestamp(word="entire", start=0.54, end=0.78),
            WordTimestamp(word="building", start=0.80, end=1.08),
            WordTimestamp(word="for", start=1.10, end=1.22),
            WordTimestamp(word="cash", start=1.24, end=1.55),
            WordTimestamp(word="and", start=1.57, end=1.70),
            WordTimestamp(word="immediately", start=1.72, end=2.10),
            WordTimestamp(word="fired", start=2.12, end=2.40),
            WordTimestamp(word="everyone.", start=2.42, end=2.80),
        ]

        chunks = chunk_captions(words, target_words=3, max_words=4, min_hold_sec=0.45, max_wps=3.5)
        self.assertGreaterEqual(len(chunks), 3)
        for idx, ch in enumerate(chunks):
            self.assertLessEqual(len(ch["words"]), 4)
            # Check No Hanging Connectors on every non-final chunk in same phrase
            if idx + 1 < len(chunks):
                last_tok = ch["words"][-1]["word"].strip(".,!?").lower()
                self.assertNotIn(
                    last_tok,
                    HANGING_CONNECTORS,
                    f"Chunk {idx} ended on dangling connector '{last_tok}': {ch['text']}",
                )
            # Min hold check (except where next word starts immediately)
            if idx == len(chunks) - 1:
                self.assertGreaterEqual(ch["end"] - ch["start"], 0.45)

    def test_editorial_linter_ai_slop_em_dash_bytecutsfm_fact_check_and_readability(self) -> None:
        from editor.pipeline.spec_linter import lint_spec
        from editor.pipeline.spec_schema import CalloutCard, EditSpec, FactSource, HookConfig

        sloppy = EditSpec(
            channel_slug="bytecutsfm",
            lead_id="101",
            source_video_path="dummy.mp4",
            duration_sec=32.0,
            hook=HookConfig(
                headline="This game-changer GPU — unlocks 10x faster local models for everyone today right now",
                subtext="Wait for it: 64GB VRAM at $299",
                duration_sec=1.2,
            ),
            callouts=[CalloutCard(text="98% faster inference", start_sec=4.0, duration_sec=0.8)],
        )
        rep = lint_spec(sloppy)
        self.assertFalse(rep.ok)
        err_codes = {e.code for e in rep.errors}
        warn_codes = {w.code for w in rep.warnings}
        self.assertIn("HOOK_TOO_LONG", err_codes)
        self.assertIn("HOOK_DURATION_TOO_SHORT", err_codes)
        self.assertIn("AI_SLOP_EM_DASH", warn_codes)
        self.assertIn("AI_SLOP_PHRASE", warn_codes)
        self.assertIn("UNBACKED_CLAIM", warn_codes)
        self.assertIn("CALLOUT_SHORT_DWELL", warn_codes)

        # Clean spec WITH fact_sources passes even in --strict mode
        clean = EditSpec(
            channel_slug="bytecutsfm",
            lead_id="102",
            source_video_path="dummy.mp4",
            duration_sec=32.0,
            hook=HookConfig(
                headline="$299 GPU Beats $4,000 Server",
                subtext="64GB unified benchmark test",
                duration_sec=2.6,
            ),
            callouts=[CalloutCard(text="42 tok/s verified run", start_sec=5.0, duration_sec=1.6)],
            fact_sources=[
                FactSource(
                    claim="$299 GPU vs $4,000 server",
                    source_url="https://example.com/benchmarks/2026",
                )
            ],
        )
        clean_rep = lint_spec(clean, strict=True)
        self.assertTrue(clean_rep.ok, clean_rep.format_summary())
        self.assertEqual(len(clean_rep.unbacked_claims), 0)

    def test_sfx_confinement_volume_clamping_guardrails_and_ffmpeg_filtergraph(self) -> None:
        from editor.pipeline.audio_mixer import (
            build_audio_mix_filtergraph,
            clamp_music_volume,
            clamp_sfx_volume,
            resolve_confined_sfx_path,
            validate_audio_mix,
        )
        from editor.pipeline.spec_schema import AudioMixConfig, EditSpec, SfxCue

        with tempfile.TemporaryDirectory() as tmpdir:
            sfx_root = Path(tmpdir)
            (sfx_root / "whoosh").mkdir()
            (sfx_root / "music_beds").mkdir()
            whoosh_file = sfx_root / "whoosh" / "soft.wav"
            bed_file = sfx_root / "music_beds" / "ambient.mp3"
            whoosh_file.write_bytes(b"RIFFdemo")
            bed_file.write_bytes(b"ID3demo")

            # 1. Path traversal MUST be rejected
            with self.assertRaises(ValueError):
                resolve_confined_sfx_path("../../etc/passwd", sfx_root=sfx_root)
            with self.assertRaises(ValueError):
                resolve_confined_sfx_path("/etc/passwd", sfx_root=sfx_root)

            # 2. Volume clamping math
            self.assertEqual(clamp_music_volume(0.40), 0.10)
            self.assertEqual(clamp_music_volume(0.01), 0.05)
            self.assertEqual(clamp_music_volume(None), 0.08)
            self.assertEqual(clamp_sfx_volume(0.99, in_gap=False), 0.35)
            self.assertEqual(clamp_sfx_volume(0.01, in_gap=False), 0.15)
            self.assertEqual(clamp_sfx_volume(None, in_gap=False), 0.25)
            self.assertEqual(clamp_sfx_volume(0.95, in_gap=True), 0.60)
            self.assertEqual(clamp_sfx_volume(0.10, in_gap=True), 0.40)
            self.assertEqual(clamp_sfx_volume(None, in_gap=True), 0.45)

            # 3. Guardrails: intro < 1.0s, bytecutsfm < 3.0s spacing, outro < 1.5s, missing file skipped cleanly
            spam_spec = EditSpec(
                channel_slug="bytecutsfm",
                lead_id="201",
                source_video_path="dummy.mp4",
                duration_sec=20.0,
                audio_mix=AudioMixConfig(
                    music_bed="music_beds/ambient.mp3",
                    music_volume=0.5,  # clamped to 0.10
                    sfx_cues=[
                        SfxCue(id="whoosh/soft.wav", at_sec=0.4, volume=0.9),
                        SfxCue(id="whoosh/soft.wav", at_sec=1.8, volume=0.2, in_gap=True),
                        SfxCue(id="whoosh/missing.wav", at_sec=10.0),
                        SfxCue(id="whoosh/soft.wav", at_sec=19.2),
                    ],
                ),
            )
            val = validate_audio_mix(spam_spec, sfx_root=sfx_root)
            warn_codes = {w.code for w in val.warnings}
            self.assertIn("SFX_INTRO_WINDOW", warn_codes)
            self.assertIn("SFX_SPAM_BYTECUTSFM", warn_codes)
            self.assertIn("SFX_MISSING_FILE", warn_codes)
            self.assertIn("SFX_OUTRO_WINDOW", warn_codes)
            self.assertEqual(len(val.resolved_cues), 3)

            # 4. Deterministic FFmpeg filtergraph check
            inputs, fg, _ = build_audio_mix_filtergraph("voice.m4a", spam_spec, sfx_root=sfx_root)
            self.assertIn("volume=0.100", fg)
            self.assertIn("volume=0.350,adelay=400|400", fg)
            self.assertIn("volume=0.400,adelay=1800|1800", fg)
            self.assertIn("amix=inputs=5:duration=first", fg)
            self.assertIn("loudnorm=I=-14.0:TP=-1.5:LRA=11[outa]", fg)
            self.assertEqual(inputs[0:2], ["-i", "voice.m4a"])

    def test_hook_remixer_mode_a_and_mode_b_timestamp_shifting(self) -> None:
        from editor.pipeline.hook_remixer import (
            build_remix_spec,
            build_spoken_hook_splice_filtergraph,
        )
        from editor.pipeline.spec_schema import (
            AudioMixConfig,
            EditSpec,
            HookConfig,
            SfxCue,
            WordTimestamp,
        )

        base = EditSpec(
            channel_slug="castcutsfm",
            lead_id="042",
            source_video_path="source.mp4",
            prepared_video_path="work/castcutsfm_042_prepared.mp4",
            prepared_audio_path="work/castcutsfm_042_audio.m4a",
            duration_sec=30.0,
            hook=HookConfig(headline="Original Hook Line", subtext="Old sub", duration_sec=2.5),
            captions=[
                WordTimestamp(word="Old", start=0.2, end=0.5),
                WordTimestamp(word="hook", start=0.6, end=1.1),
                WordTimestamp(word="Body", start=3.0, end=3.4),
                WordTimestamp(word="starts", start=3.5, end=3.9),
                WordTimestamp(word="here.", start=4.0, end=4.5),
            ],
            audio_mix=AudioMixConfig(
                sfx_cues=[
                    SfxCue(id="whoosh/old.wav", at_sec=1.5),
                    SfxCue(id="pop/body.wav", at_sec=5.0),
                ]
            ),
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            specs_dir = Path(tmpdir) / "specs"
            work_dir = Path(tmpdir) / "work"

            # Mode A: Visual Hook Card Swap — body media, captions, SFX untouched
            plan_a = build_remix_spec(
                base,
                variant="vB",
                hook_headline="3 Numbers That Broke The Debate",
                hook_duration=2.8,
                specs_dir=specs_dir,
                work_dir=work_dir,
                execute_media_ops=False,
            )
            self.assertEqual(plan_a.mode, "visual_swap")
            self.assertEqual(plan_a.delta_sec, 0.0)
            self.assertEqual(plan_a.spec.resolved_basename(), "castcutsfm_042_vB")
            self.assertEqual(plan_a.spec.prepared_video_path, base.prepared_video_path)
            self.assertEqual(plan_a.spec.captions, base.captions)
            self.assertEqual(plan_a.spec.audio_mix.sfx_cues, base.audio_mix.sfx_cues)
            self.assertTrue(plan_a.spec_path.is_file())

            # Mode B: Spoken Hook Splice (H=3.5s + 0.25s pause = 3.75s, B=3.0s => delta = +0.75s)
            new_words = [
                WordTimestamp(word="Stop", start=0.0, end=0.4),
                WordTimestamp(word="scrolling.", start=0.45, end=1.1),
            ]
            plan_b = build_remix_spec(
                base,
                variant="vC",
                hook_headline="Why Did He Walk Off Stage?",
                hook_audio_path="fake_new_hook.wav",
                replace_until_sec=3.0,
                specs_dir=specs_dir,
                work_dir=work_dir,
                probe_fn=lambda _p: 3.5,
                transcribe_fn=lambda _p: new_words,
                execute_media_ops=False,
            )
            self.assertEqual(plan_b.mode, "spoken_splice")
            self.assertAlmostEqual(plan_b.delta_sec, 0.75, places=3)
            self.assertAlmostEqual(plan_b.spec.duration_sec, 30.75, places=3)
            # Old hook words (< 3.0s) replaced by new_words; body words shifted by +0.75s
            words_out = plan_b.spec.captions
            self.assertEqual([w.word for w in words_out], ["Stop", "scrolling.", "Body", "starts", "here."])
            self.assertAlmostEqual(words_out[2].start, 3.75, places=3)
            self.assertAlmostEqual(words_out[4].end, 5.25, places=3)
            # Old hook SFX (1.5s) dropped; body SFX (5.0s) shifted to 5.75s
            self.assertEqual(len(plan_b.spec.audio_mix.sfx_cues), 1)
            self.assertAlmostEqual(plan_b.spec.audio_mix.sfx_cues[0].at_sec, 5.75, places=3)

            fg = build_spoken_hook_splice_filtergraph(3.0, pause_sec=0.25)
            self.assertIn("aresample=48000", fg)
            self.assertIn("atrim=start=3.000", fg)
            self.assertIn("concat=n=2:v=0:a=1", fg)

    def test_cli_defaults_castcutsfm_to_pulsecut_and_face_tracker_centers_on_face_x(self) -> None:
        from editor import cli as editor_cli
        from editor.pipeline import face_tracker

        parser = editor_cli.build_parser()

        # 1. CastCutsFM defaults to pulsecut, explicit --engine overrides cleanly, ByteCutsFM defaults to hyperframes.
        cast_args = parser.parse_args(["prep", "--channel", "castcutsfm", "--lead", "10", "--source", "in.mp4"])
        self.assertEqual(editor_cli._spec_from_args(cast_args).engine, "pulsecut")

        cast_remotion = parser.parse_args(
            ["prep", "--channel", "castcutsfm", "--lead", "10", "--source", "in.mp4", "--engine", "remotion"]
        )
        self.assertEqual(editor_cli._spec_from_args(cast_remotion).engine, "remotion")

        byte_args = parser.parse_args(["prep", "--channel", "bytecutsfm", "--lead", "22", "--source", "in.mp4"])
        self.assertEqual(editor_cli._spec_from_args(byte_args).engine, "hyperframes")

        # 2. face_tracker centers crop horizontally on detected face X-center (with crop_left compensation)
        #    and linearly interpolates smoothly between keyframes (zero staircase teleporting).
        #    1920x1080 -> 9:16 crop_width = 606; face at x=1200 with crop_left=100 => eff_face=1100 => x = 1100 - 303 = 797.0
        #    At t=5.0, face at x=1400 => x = 997.0 (200px over 5s = 40 px/s <= 45 px/s cap)
        fake_samples = [
            (0.0, 1200.0, 1200.0),
            (5.0, 1400.0, 1400.0),
        ]
        with patch.object(face_tracker, "track_face_centers", return_value=fake_samples):
            expr = face_tracker.crop_x_expression(
                "dummy.mp4",
                source_width=1820,
                source_height=1080,
                duration=10.0,
                center_fraction=0.5,
                crop_left=100,
            )
        self.assertEqual(expr, "if(lt(t,5.000),(797.0+(+200.0)*(t-0.000)/5.000),997.0)")


if __name__ == "__main__":
    unittest.main()
