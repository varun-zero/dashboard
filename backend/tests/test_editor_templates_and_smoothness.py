"""Unit & integration tests for predefined Reels/Shorts templates, smooth framing,
true Left/Right split-screen, multi-person auto-fallback, and broadcast ASS captions.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))


class EditorTemplatesAndSmoothnessTests(unittest.TestCase):
    def test_predefined_templates_catalog_and_channel_defaults(self) -> None:
        from editor.pipeline.templates import (
            TEMPLATE_IDS,
            default_template_for_channel,
            list_templates,
            resolve_template,
        )

        self.assertEqual(len(TEMPLATE_IDS), 5)
        catalog = list_templates()
        ids = {t["id"] for t in catalog}
        self.assertEqual(
            ids,
            {
                "podcast_wide_blur",
                "podcast_speaker_lock",
                "podcast_split_dual",
                "tech_explainer_clean",
                "cinematic_locked_center",
            },
        )
        self.assertEqual(default_template_for_channel("castcutsfm"), "podcast_speaker_lock")
        self.assertEqual(default_template_for_channel("bytecutsfm"), "tech_explainer_clean")
        self.assertEqual(default_template_for_channel("other"), "podcast_wide_blur")

        # Every template respects the synchronized mobile safe zone (top=288, bottom=672, left=48, right=192)
        for tpl_id in TEMPLATE_IDS:
            tpl = resolve_template(tpl_id)
            self.assertEqual(tpl.motion.fps, 30)
            self.assertGreaterEqual(tpl.motion.min_segment_sec, 2.4)
            self.assertLessEqual(tpl.motion.max_zoom, 1.06)
            self.assertEqual(tpl.captions.margin_l, tpl.captions.margin_r)
            self.assertGreaterEqual(tpl.captions.margin_r, 192)
            self.assertGreaterEqual(tpl.captions.margin_v, 672)
            self.assertGreaterEqual(tpl.captions.hook_margin_v, 288)
            self.assertGreaterEqual(tpl.captions.outline_px, 6)

    def test_enforce_smooth_cuts_merges_micro_cuts_and_clamps_zoom(self) -> None:
        from editor.pipeline.spec_schema import CutSegment, EditSpec
        from editor.pipeline.templates import apply_template_rules, enforce_smooth_cuts, resolve_template

        tpl = resolve_template("podcast_wide_blur")
        choppy = [
            CutSegment(start_sec=0.0, end_sec=3.0, zoom=1.0),
            CutSegment(start_sec=3.2, end_sec=4.0, zoom=1.20),  # tiny gap 0.2s + short 0.8s flash + huge zoom
            CutSegment(start_sec=5.1, end_sec=5.9, zoom=1.18),  # short 0.8s island close to previous
            CutSegment(start_sec=9.0, end_sec=14.0, zoom=1.15),
        ]
        smooth = enforce_smooth_cuts(choppy, tpl, source_duration=20.0)
        self.assertEqual(len(smooth), 2)
        self.assertAlmostEqual(smooth[0].start_sec, 0.0, places=2)
        self.assertAlmostEqual(smooth[0].end_sec, 5.9, places=2)
        # podcast_wide_blur locks zoom to 1.0 (zero zoom pops)
        for seg in smooth:
            self.assertEqual(seg.zoom, 1.0)
            self.assertGreaterEqual(seg.end_sec - seg.start_sec, tpl.motion.min_segment_sec)

        # Cinematic template allows gentle <= 1.05 zoom ONLY on segments >= 3.2s
        spec = EditSpec(
            channel_slug="castcutsfm",
            lead_id="4",
            source_video_path="in.mp4",
            cuts=[
                CutSegment(start_sec=0.0, end_sec=2.9, zoom=1.25),  # too short for zoom -> 1.0
                CutSegment(start_sec=4.0, end_sec=9.0, zoom=1.25),  # >= 3.2s -> clamped to 1.05
            ],
        )
        normalized, cine_tpl = apply_template_rules(spec, template_id="cinematic_locked_center")
        self.assertEqual(normalized.template, "cinematic_locked_center")
        self.assertEqual(normalized.layout_mode, "full_vertical")
        self.assertEqual(normalized.cuts[0].zoom, 1.0)
        self.assertEqual(normalized.cuts[1].zoom, cine_tpl.motion.max_zoom)

    def test_face_tracker_smooth_lerp_velocity_clamp_and_deadband_lock(self) -> None:
        from editor.pipeline.face_tracker import build_crop_x_expression_from_samples, classify_scene_faces

        # 1. Steady speaker within deadband -> rock-solid single constant (ZERO jitter)
        steady_samples = [(0.0, 960.0), (1.0, 972.0), (2.0, 955.0), (3.0, 966.0)]
        steady_expr = build_crop_x_expression_from_samples(
            steady_samples,
            source_width=1920,
            source_height=1080,
            already_smoothed=True,
            deadband_px=48.0,
            max_pan_px_per_sec=45.0,
        )
        self.assertNotIn("if(", steady_expr)
        self.assertAlmostEqual(float(steady_expr), 657.0, delta=15.0)

        # 2. Sudden teleport sample (200 -> 1600 in 1s) -> velocity-clamped to <= 45 px/s + continuous lerp
        jump_samples = [(0.0, 400.0), (1.0, 1500.0), (2.0, 1500.0)]
        lerp_expr = build_crop_x_expression_from_samples(
            jump_samples,
            source_width=1920,
            source_height=1080,
            already_smoothed=True,
            deadband_px=20.0,
            max_pan_px_per_sec=45.0,
        )
        self.assertIn("*(t-", lerp_expr)
        # Max travel over 2 seconds at 45 px/s is 90px from start (~97.0 -> ~187.0), never jumping to 1197!
        self.assertNotIn("1197", lerp_expr)

        # 3. Multi-person wide-shot classifier detects 2-3 speaker podcast frames
        multi_frames = [
            (0.0, [380.0, 1480.0]),
            (1.0, [400.0, 960.0, 1510.0]),
            (2.0, [390.0, 1490.0]),
            (3.0, [395.0, 1500.0]),
        ]
        is_multi, ratio, clusters, _primary = classify_scene_faces(multi_frames, 1920)
        self.assertTrue(is_multi)
        self.assertEqual(ratio, 1.0)
        self.assertEqual(len(clusters), 2)
        self.assertLess(clusters[0], 500.0)
        self.assertGreater(clusters[1], 1400.0)

        # Single centered speaker is NOT flagged as multi-person
        solo_frames = [(0.0, [940.0]), (1.0, [965.0]), (2.0, [955.0]), (3.0, [950.0])]
        is_multi_solo, _r, _c, primary_solo = classify_scene_faces(solo_frames, 1920)
        self.assertFalse(is_multi_solo)
        self.assertAlmostEqual(primary_solo, 952.5, delta=5.0)

    def test_media_tools_true_left_right_split_and_multi_person_fallback(self) -> None:
        from editor.pipeline import face_tracker, media_tools
        from editor.pipeline.spec_schema import EditSpec

        # 1. split_screen WITHOUT secondary_video_path MUST crop distinct left & right regions
        split_spec = EditSpec(
            channel_slug="castcutsfm",
            lead_id="4",
            template="podcast_split_dual",
            layout_mode="split_screen",
            source_video_path="nonexistent_wide.mp4",
        )
        chain, out_lbl = media_tools._base_chains(split_spec)
        self.assertEqual(out_lbl, "[outv]")
        self.assertIn("crop=trunc(iw/2/2)*2:ih:0:0", chain)
        self.assertIn("crop=trunc(iw/2/2)*2:ih:iw-trunc(iw/2/2)*2:0", chain)
        self.assertIn("vstack=inputs=2", chain)
        self.assertIn("fps=30", chain)

        # 2. podcast_speaker_lock automatically falls back to podcast_wide_blur on multi-person wide shot
        multi_analysis = face_tracker.SceneFramingAnalysis(
            source_width=1920,
            source_height=1080,
            is_multi_person=True,
            multi_face_ratio=0.85,
            cluster_centers=(420.0, 1480.0),
            primary_center_x=950.0,
            samples=((0.0, 420.0, 420.0), (1.0, 1480.0, 465.0)),
        )
        face_spec = EditSpec(
            channel_slug="castcutsfm",
            lead_id="4",
            template="podcast_speaker_lock",
            layout_mode="face_track",
            source_video_path="wide_podcast.mp4",
        )
        with (
            patch.object(media_tools, "probe_media", return_value={"width": 1920, "height": 1080, "duration_sec": 30.0, "fps": 30.0, "has_audio": True}),
            patch.object(face_tracker, "analyze_scene_framing", return_value=multi_analysis),
        ):
            fb_chain, _ = media_tools._base_chains(face_spec, input_video=Path("wide_podcast.mp4"))
        self.assertIn("gblur=sigma=28", fb_chain)
        self.assertIn("overlay=x=(W-w)/2", fb_chain)
        self.assertNotIn("if(lt(t,", fb_chain)

    def test_build_ass_symmetric_safe_margins_active_word_pop_and_hook_banner(self) -> None:
        from editor.pipeline.caption_chunker import chunk_captions
        from editor.pipeline.pulsecut_engine import build_ass
        from editor.pipeline.spec_schema import EditSpec, HookConfig, WordTimestamp

        spec = EditSpec(
            channel_slug="castcutsfm",
            lead_id="4",
            engine="pulsecut",
            template="podcast_wide_blur",
            layout_mode="blurred_backdrop",
            source_video_path="in.mp4",
            hook=HookConfig(headline="Why Most Men Fail Alone", subtext="Modern Wisdom", duration_sec=2.8),
            captions=[
                WordTimestamp(word="Real", start=0.2, end=0.5),
                WordTimestamp(word="discipline", start=0.5, end=1.0),
                WordTimestamp(word="beats", start=1.0, end=1.4),
                WordTimestamp(word="mood.", start=1.4, end=1.9),
            ],
        )
        chunks = chunk_captions(spec.captions)
        ass = build_ass(spec, chunks)

        # Symmetric horizontal margins 192,192 (centered at x=540 inside right rail), MarginV=690 >= 672
        self.assertIn(",1,6,3,2,192,192,690,1", ass)
        # Never the old invisible BorderStyle=3,Outline=0 bug or slow karaoke {\k}
        self.assertNotIn(",3,0,0,2,48,192,672,1", ass)
        self.assertNotIn(r"{\k", ass)
        # Hook banner rendered on Layer 1 in safe top band (Alignment=8, MarginV=308)
        self.assertIn("Style: Hook,Inter,50,", ass)
        self.assertIn(",8,192,192,308,1", ass)
        self.assertIn("Dialogue: 1,0:00:00.00,0:00:02.80,Hook,,0,0,0,,WHY MOST MEN FAIL ALONE", ass)
        # Active-word color pop uses #F59E0B -> &H000B9EF5&
        self.assertIn(r"\c&H000B9EF5&", ass)

    def test_linter_flags_stutter_micro_cuts_and_cli_template_flag(self) -> None:
        from editor import cli as editor_cli
        from editor.pipeline.spec_linter import lint_spec
        from editor.pipeline.spec_schema import CutSegment, EditSpec

        stutter_spec = EditSpec(
            channel_slug="castcutsfm",
            lead_id="4",
            source_video_path="in.mp4",
            cuts=[
                CutSegment(start_sec=0.0, end_sec=0.7, zoom=1.0),
                CutSegment(start_sec=1.5, end_sec=5.0, zoom=1.22),
            ],
        )
        rep = lint_spec(stutter_spec)
        warn_codes = {w.code for w in rep.warnings}
        self.assertIn("CUT_TOO_SHORT_STUTTER", warn_codes)
        self.assertIn("ZOOM_TOO_AGGRESSIVE", warn_codes)

        parser = editor_cli.build_parser()
        args = parser.parse_args(
            [
                "prep",
                "--channel", "castcutsfm",
                "--lead", "4",
                "--source", "in.mp4",
                "--template", "podcast_wide_blur",
                "--cuts", json.dumps([
                    {"start_sec": 0.0, "end_sec": 2.0, "zoom": 1.2},
                    {"start_sec": 2.2, "end_sec": 5.5, "zoom": 1.15},
                ]),
            ]
        )
        spec = editor_cli._spec_from_args(args)
        self.assertEqual(spec.template, "podcast_wide_blur")
        self.assertEqual(spec.layout_mode, "blurred_backdrop")
        # Template bridged the 0.2s gap and locked zoom to 1.0
        self.assertEqual(len(spec.cuts), 1)
        self.assertEqual(spec.cuts[0].zoom, 1.0)


if __name__ == "__main__":
    unittest.main()
