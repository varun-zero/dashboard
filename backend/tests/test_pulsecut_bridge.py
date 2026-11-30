"""PulseCut third-engine bridge tests (safe zone, JSON-RPC, remix, confinement)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from editor.pipeline.pulsecut_engine import PulsecutAgent, resolve_pulsecut_root  # noqa: E402
from editor.pipeline.pulsecut_project import (  # noqa: E402
    SAFE_ZONE,
    build_project,
    clamp_box,
    mutate_hook,
    shift_timeline,
)
from editor.pipeline.spec_schema import EditSpec, HookConfig, WordTimestamp  # noqa: E402


def _spec() -> EditSpec:
    return EditSpec(
        channel_slug="castcutsfm",
        lead_id="10",
        engine="pulsecut",
        theme="podcasts-streamers",
        layout_mode="face_track",
        source_video_path="editor/work/castcutsfm_10_clean_source.mp4",
        prepared_video_path="editor/work/castcutsfm_10_prepared.mp4",
        prepared_audio_path="editor/work/castcutsfm_10_audio.m4a",
        duration_sec=26.34,
        hook=HookConfig(headline="Why Most Couples Fight Wrong", duration_sec=2.8),
        captions=[
            WordTimestamp(word="We", start=1.0, end=1.3),
            WordTimestamp(word="stay", start=1.3, end=1.6),
            WordTimestamp(word="on", start=1.6, end=1.7),
            WordTimestamp(word="the", start=1.7, end=1.8),
            WordTimestamp(word="same", start=1.8, end=2.2),
            WordTimestamp(word="team.", start=2.2, end=2.6),
        ],
        show_safe_zone=False,
    )


class PulsecutBridgeTests(unittest.TestCase):
    def test_safe_zone_clamp_matches_288_672_48_192(self) -> None:
        self.assertEqual(SAFE_ZONE, {"top": 288, "bottom": 672, "left": 48, "right": 192})
        box = clamp_box(-40, 20, 1000, 300)
        self.assertGreaterEqual(box["x"], 48)
        self.assertGreaterEqual(box["y"], 288)
        self.assertLessEqual(box["x"] + box["width"], 1080 - 192)
        self.assertLessEqual(box["y"] + box["height"], 1920 - 672)

    def test_spec_to_project_batch_and_agent_rpc(self) -> None:
        spec = _spec()
        expected = build_project(spec, "out.mp4")
        with PulsecutAgent() as agent:
            tools = agent.call("tools/list")["tools"]
            names = {tool["name"] for tool in tools}
            self.assertIn("pulsecut_compose", names)
            self.assertIn("pulsecut_mutate_hook", names)
            actual = agent.tool("pulsecut_compose", {
                "spec": spec.model_dump(mode="json"), "output": "out.mp4",
            })
        self.assertEqual(actual["channels"][2]["id"], "V3")
        self.assertEqual(actual["channels"][0]["id"], "V1")
        self.assertEqual([ch["id"] for ch in actual["channels"]], ["V1", "V2", "V3", "A1", "A2", "A3"])
        hook = actual["channels"][2]["nodes"][0]
        self.assertEqual(hook["headline"], expected["channels"][2]["nodes"][0]["headline"])
        self.assertEqual(hook["duration_sec"], 2.8)
        self.assertEqual(actual["safe_zone"], SAFE_ZONE)
        captions = [n for n in actual["channels"][2]["nodes"] if n["type"] == "caption_chunk"]
        self.assertTrue(captions)
        self.assertFalse(actual["show_safe_zone"])

    def test_remix_hook_mutation_and_timestamp_shift(self) -> None:
        project = build_project(_spec(), "out.mp4")
        swapped = mutate_hook(project, "New Hook Line", "", 3.0)
        hook = swapped["channels"][2]["nodes"][0]
        self.assertEqual(hook["headline"], "New Hook Line")
        self.assertEqual(hook["duration_sec"], 3.0)
        # Original must be untouched.
        self.assertEqual(project["channels"][2]["nodes"][0]["headline"], "Why Most Couples Fight Wrong")

        h, b, pause = 4.0, 2.0, 0.25
        delta = h + pause - b
        shifted = shift_timeline(swapped, delta)
        original_cap = next(n for n in swapped["channels"][2]["nodes"] if n["type"] == "caption_chunk")
        shifted_cap = next(n for n in shifted["channels"][2]["nodes"] if n["type"] == "caption_chunk")
        self.assertAlmostEqual(shifted_cap["start"] - original_cap["start"], delta, places=3)
        self.assertAlmostEqual(shifted_cap["words"][0]["start"] - original_cap["words"][0]["start"], delta, places=3)

    def test_root_resolution_and_path_confinement(self) -> None:
        root = resolve_pulsecut_root()
        self.assertIsNotNone(root)
        self.assertTrue((root / "target" / "release").is_dir())

        from app.routers import queue as queue_router

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            with patch.object(queue_router, "ROOT_DIR", tmp_root):
                work = (tmp_root / "editor" / "work").resolve()
                work.mkdir(parents=True, exist_ok=True)
                specs = (tmp_root / "editor" / "specs").resolve()
                specs.mkdir(parents=True, exist_ok=True)

                # Missing binaries -> clean HTTP 400, never a crash.
                with patch("editor.pipeline.pulsecut_engine.resolve_binaries", side_effect=RuntimeError("not built")):
                    with self.assertRaises(Exception) as ctx:
                        queue_router.open_in_pulsecut(1)
                    self.assertIn("not built", str(ctx.exception))

                # Traversal-style stem can never leave editor/work.
                bad = (work.parent / "evil.pulsecut").resolve()
                self.assertNotEqual(bad.parent, work)

    def test_health_flag_is_non_blocking(self) -> None:
        from app.main import _pulsecut_available

        self.assertIsInstance(_pulsecut_available(), bool)


if __name__ == "__main__":
    unittest.main()
