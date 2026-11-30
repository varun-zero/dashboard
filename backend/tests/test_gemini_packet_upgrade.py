"""Tests for the upgraded Gemini check packet (EditSpec transcript + dual QC files)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.routers import queue  # noqa: E402


MINIMAL_SPEC = {
    "channel_slug": "castcutsfm",
    "lead_id": "10",
    "engine": "remotion",
    "layout_mode": "face_track",
    "theme": "podcasts-streamers",
    "source_video_path": "editor/work/castcutsfm_10_clean_source.mp4",
    "hook": {"headline": "Why Most Couples Fight Wrong", "duration_sec": 2.8},
    "duration_sec": 26.3,
    "fps": 30,
    "captions": [
        {"word": "We", "start": 1.0, "end": 1.3},
        {"word": "stay", "start": 1.3, "end": 1.6},
        {"word": "same", "start": 1.6, "end": 1.9},
        {"word": "team.", "start": 1.9, "end": 2.2},
    ],
    "fact_sources": [],
}


class GeminiPacketUpgradeTests(unittest.TestCase):
    def test_packet_includes_skill_trigger_transcript_and_dual_file_instruction(self) -> None:
        packet = queue.build_gemini_check_packet(
            channel_name="CastCutsFM",
            rulebook="Rulebook text",
            lead_notes="Lead #10 | Real title",
            clip_meta={"title": "Test", "duration_sec": 26.3, "width": 1080, "height": 1920},
            skill_slug="castcutsfm",
            spec_qc_block=queue.build_spec_qc_block(MINIMAL_SPEC),
        )
        self.assertTrue(packet.startswith("@castcutsfm-shorts-auditor-v2"))
        self.assertIn("--- EDIT SPEC & TRANSCRIPT ---", packet)
        self.assertIn("Engine / Layout / Theme: remotion | face_track | podcasts-streamers", packet)
        self.assertIn('Hook Card: "Why Most Couples Fight Wrong" (2.8s)', packet)
        self.assertIn("We stay same team.", packet)
        self.assertIn("4 words,", packet)
        self.assertIn("--- VISUAL & MULTIMODAL QC ---", packet)
        self.assertIn("BOTH attached files", packet)
        self.assertIn(".mp4", packet)
        self.assertIn("_contact_sheet.jpg", packet)
        self.assertIn("top 288px, bottom 672px, left 48px, right 192px", packet)
        self.assertIn("under 65 chars", packet)

    def test_missing_spec_is_graceful(self) -> None:
        block = queue.build_spec_qc_block(None)
        self.assertIn("No matching EditSpec found", block)
        packet = queue.build_gemini_check_packet(
            channel_name="CastCutsFM",
            rulebook="",
            lead_notes="",
            clip_meta={"title": "Test"},
            skill_slug="castcutsfm",
            spec_qc_block=block,
        )
        self.assertIn("No matching EditSpec found", packet)
        self.assertIn("--- SOURCE OUTLIER / CONCEPT NOTES ---", packet)

    def test_resolve_edit_spec_confines_to_specs_dir_and_ignores_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            queue.SPECS_DIR  # ensure attribute exists
            with patch.object(queue, "SPECS_DIR", tmp_path):
                good = tmp_path / "castcutsfm_10.json"
                good.write_text(json.dumps(MINIMAL_SPEC), encoding="utf-8")
                self.assertEqual(queue._resolve_edit_spec("C:/elsewhere/castcutsfm_10.mp4", "castcutsfm")["lead_id"], "10")

                bad = tmp_path / "broken.json"
                bad.write_text("{not json", encoding="utf-8")
                self.assertIsNone(queue._resolve_edit_spec("C:/elsewhere/broken.mp4", "castcutsfm"))

                self.assertIsNone(queue._resolve_edit_spec("C:/elsewhere/../evil.mp4", "castcutsfm"))
                self.assertIsNone(queue._resolve_edit_spec(None, "castcutsfm"))

    def test_lead_packet_notes_contains_real_lead_context(self) -> None:
        lead = SimpleNamespace(
            id=10,
            source_title="12 Things That Decide Compatibility In A Relationship",
            creator_name="Chris Williamson",
            creator_subscribers=4530000,
            views=171816,
            outlier_ratio=4.41,
            source_url="https://www.youtube.com/shorts/MjnETbLkF5c",
            transcript_or_notes="anchor notes",
            hook_breakdown="sharp claim",
        )
        notes = queue.format_lead_packet_notes(lead)
        self.assertIn("Lead #10", notes)
        self.assertIn("Chris Williamson", notes)
        self.assertIn("171,816", notes)
        self.assertIn("4.41x", notes)
        self.assertIn("anchor notes", notes)


if __name__ == "__main__":
    unittest.main()
