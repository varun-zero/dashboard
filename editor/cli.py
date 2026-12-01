"""Unified CLI for the dual-engine YouTube Shorts editor.

    python editor/cli.py prep|render|qc|run-all|hf-catalog --help
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from editor.pipeline import media_tools  # noqa: E402
from editor.pipeline.audio_mixer import mix_audio_with_sfx  # noqa: E402
from editor.pipeline.hook_remixer import build_remix_spec  # noqa: E402
from editor.pipeline.hyperframes_engine import (  # noqa: E402
    HF_DIR,
    check_node_version,
    render_with_hyperframes,
)
from editor.pipeline.remotion_engine import render_with_remotion  # noqa: E402
from editor.pipeline.spec_linter import lint_spec  # noqa: E402
from editor.pipeline.spec_schema import (  # noqa: E402
    CutSegment,
    EditSpec,
    HookConfig,
    WatermarkCrop,
    AudioConfig,
)
from editor.pipeline.templates import (  # noqa: E402
    TEMPLATE_IDS,
    apply_template_rules,
    enforce_smooth_cuts,
    list_templates,
    resolve_template,
)

SPECS_DIR = ROOT / "editor" / "specs"
WORK_DIR = ROOT / "editor" / "work"
READY_DIR = ROOT / "storage" / "ready_edits"


def _npx_bin() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _parse_cuts(raw: str | None, duration: float) -> list[CutSegment]:
    if not raw:
        return []
    data = json.loads(raw)
    return [CutSegment(**item) for item in data]


def prepare_spec(
    spec: EditSpec,
    transcribe: bool = True,
    *,
    auto_clip: bool = False,
    auto_jump_cuts: bool = False,
) -> EditSpec:
    """Trim, reframe, normalize, split audio, transcribe, and persist EditSpec."""
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    basename = spec.resolved_basename()

    source = Path(spec.source_video_path)
    if not source.is_file():
        raise FileNotFoundError(f"Source video not found: {source}")

    src_info = media_tools.probe_media(source)
    spec, tpl = apply_template_rules(
        spec,
        explicit_layout=bool(spec.template is None and spec.layout_mode != "blurred_backdrop"),
        source_duration=float(src_info.get("duration_sec") or 0.0) or None,
    )
    print(f"[template] {tpl.id} ({tpl.name}) -> layout={spec.layout_mode}, motion={tpl.motion.camera_motion}, max_zoom={tpl.motion.max_zoom}")

    # Optional transcript-guided auto-clip selection and/or dead-air jump-cut planning.
    if (auto_clip or auto_jump_cuts) and not spec.cuts:
        from editor.pipeline.clip_finder import (
            build_jump_cut_plan,
            cuts_to_segments,
            find_best_clips,
        )
        from editor.pipeline.transcribe import transcribe_words

        try:
            src_audio = WORK_DIR / f"{basename}_source_audio.m4a"
            media_tools.extract_normalized_audio(source, src_audio, spec.audio.normalize_lufs)
            src_words = transcribe_words(src_audio)
            if auto_clip:
                found = find_best_clips(
                    src_words,
                    top_k=1,
                    pause_threshold_sec=tpl.motion.pause_threshold_sec,
                    punch_in_zoom=tpl.motion.max_zoom,
                )
                candidates = found.get("candidates") or []
                if candidates:
                    best = candidates[0]
                    if auto_jump_cuts and best.get("cuts"):
                        spec.cuts = cuts_to_segments(best["cuts"])
                    else:
                        spec.cuts = [CutSegment(start_sec=best["start"], end_sec=best["end"], zoom=1.0)]
                    if not (spec.hook.headline or "").strip() and best.get("suggested_hook"):
                        spec.hook.headline = best["suggested_hook"]
                    print(
                        f"[auto-clip] selected {best['start']:.1f}s-{best['end']:.1f}s "
                        f"(score {best['score']}/100, {len(spec.cuts)} cut(s))"
                    )
            elif auto_jump_cuts and src_words:
                cuts, trimmed = build_jump_cut_plan(
                    src_words,
                    0.0,
                    float(src_info["duration_sec"]),
                    pause_threshold_sec=tpl.motion.pause_threshold_sec,
                    punch_in_zoom=tpl.motion.max_zoom,
                    min_segment_sec=tpl.motion.min_segment_sec,
                    min_zoom_segment_sec=tpl.motion.min_zoom_segment_sec,
                )
                spec.cuts = cuts_to_segments(cuts)
                print(
                    f"[auto-jump-cuts] planned {len(spec.cuts)} segments "
                    f"(trimmed to {trimmed:.1f}s from {src_info['duration_sec']:.1f}s)"
                )
        except Exception as exc:
            print(f"WARNING: auto-clip/jump-cut planning skipped ({exc}); using full source.")

    if spec.cuts:
        spec.cuts = enforce_smooth_cuts(
            spec.cuts,
            tpl,
            source_duration=float(src_info.get("duration_sec") or 0.0) or None,
        )

    cuts_path = WORK_DIR / f"{basename}_cuts.mp4"
    media_tools.build_cut_concat(source, spec.cuts, cuts_path)
    cut_info = media_tools.probe_media(cuts_path)
    spec.duration_sec = round(cut_info["duration_sec"], 3)

    prepared = WORK_DIR / f"{basename}_prepared.mp4"
    media_tools.reframe_and_normalize(spec, cuts_path, prepared)
    spec.prepared_video_path = str(prepared)

    audio = WORK_DIR / f"{basename}_audio.m4a"
    media_tools.extract_normalized_audio(prepared, audio, spec.audio.normalize_lufs)
    spec.prepared_audio_path = str(audio)

    if transcribe:
        from editor.pipeline.transcribe import transcribe_words

        try:
            spec.captions = transcribe_words(audio)
        except Exception as exc:  # transcription is optional for a render
            print(f"WARNING: transcription unavailable ({exc}); continuing without captions.")

    spec_path = SPECS_DIR / f"{basename}.json"
    spec_path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    print(f"[prep] spec written: {spec_path}")
    print(f"[prep] prepared video: {prepared}")
    print(f"[prep] separate audio: {audio}")
    return spec


def _maybe_mix_audio(spec: EditSpec) -> EditSpec:
    """If audio_mix defines a music_bed or SFX cues, bake deterministic mix into audio track."""
    if not (spec.audio_mix.music_bed or spec.audio_mix.sfx_cues):
        return spec
    if not spec.prepared_audio_path or not Path(spec.prepared_audio_path).is_file():
        return spec
    mixed_out = WORK_DIR / f"{spec.resolved_basename()}_mixed.m4a"
    _, validation = mix_audio_with_sfx(spec.prepared_audio_path, spec, mixed_out)
    for warn in validation.warnings:
        print(f"[audio_mix][WARN:{warn.code}] {warn.message}")
    updated = spec.model_copy(deep=True)
    updated.prepared_audio_path = str(mixed_out)
    return updated


def render_spec(spec: EditSpec, *, strict: bool = False) -> Path:
    report = lint_spec(spec, strict=strict)
    print(report.format_summary())
    if not report.ok:
        raise RuntimeError(
            f"Pre-render editorial linter blocked render:\n{report.format_summary()}"
        )

    render_ready_spec = _maybe_mix_audio(spec)
    READY_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = READY_DIR / f"{render_ready_spec.resolved_basename()}.mp4"
    if render_ready_spec.engine == "remotion":
        render_with_remotion(render_ready_spec, out_mp4)
    elif render_ready_spec.engine == "pulsecut":
        from editor.pipeline.pulsecut_engine import project_path_for, render_with_pulsecut

        render_with_pulsecut(
            render_ready_spec,
            out_mp4,
            project_path_for(render_ready_spec),
        )
    else:
        render_with_hyperframes(render_ready_spec, out_mp4)
    print(f"[render] {render_ready_spec.engine} -> {out_mp4}")
    return out_mp4


def qc_video(video: Path, basename: str | None = None) -> Path:
    from editor.pipeline import contact_sheet

    READY_DIR.mkdir(parents=True, exist_ok=True)
    out_jpg = READY_DIR / f"{basename or video.stem}_contact_sheet.jpg"
    contact_sheet.build_contact_sheet(video, out_jpg, work_dir=WORK_DIR / "qc_frames")
    print(f"[qc] contact sheet -> {out_jpg}")
    return out_jpg


def _common_prep_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--channel", required=True, help="Channel slug")
    parser.add_argument("--lead", required=True, help="Lead id (e.g. 001)")
    parser.add_argument("--source", required=True, help="Source video path")
    parser.add_argument("--secondary", help="Optional second video for split_screen")
    parser.add_argument("--engine", choices=["hyperframes", "remotion", "pulsecut"], default=None)
    parser.add_argument("--quality", choices=["draft", "delivery", "high"], default=None)
    parser.add_argument(
        "--template",
        choices=list(TEMPLATE_IDS),
        default=None,
        help="Predefined Reels/Shorts template with locked framing, smooth pacing, and caption rules",
    )
    parser.add_argument("--layout", choices=["full_vertical", "blurred_backdrop", "face_track", "split_screen"], default=None)
    parser.add_argument("--theme", default=None)
    parser.add_argument("--hook-headline", default=None)
    parser.add_argument("--hook-subtext", default=None)
    parser.add_argument("--hook-duration", type=float, default=None)
    parser.add_argument("--skip-transcribe", action="store_true")
    parser.add_argument("--watermark-top", type=int, default=None)
    parser.add_argument("--watermark-bottom", type=int, default=None)
    parser.add_argument("--watermark-left", type=int, default=None)
    parser.add_argument("--watermark-right", type=int, default=None)
    parser.add_argument("--cuts", help='JSON array: [{"start_sec":0,"end_sec":4,"zoom":1.0}]')
    parser.add_argument("--auto-clip", action="store_true", help="Automatically find the highest-scoring 22-55s segment from transcript")
    parser.add_argument("--auto-jump-cuts", action="store_true", help="Automatically trim dead air pauses with subtle punch-in zoom")
    parser.add_argument("--output-basename", default=None)
    parser.add_argument("--strict", action="store_true", help="Fail render on editorial linter warnings")


def _spec_from_args(args: argparse.Namespace) -> EditSpec:
    kwargs: dict = {
        "channel_slug": args.channel,
        "lead_id": args.lead,
        "source_video_path": args.source,
    }
    if getattr(args, "secondary", None):
        kwargs["secondary_video_path"] = args.secondary
    if getattr(args, "engine", None):
        kwargs["engine"] = args.engine
    elif str(args.channel).strip().lower() == "castcutsfm":
        kwargs["engine"] = "pulsecut"
    if getattr(args, "quality", None):
        kwargs["quality"] = args.quality
    explicit_template = getattr(args, "template", None)
    explicit_layout = getattr(args, "layout", None)
    explicit_theme = getattr(args, "theme", None)
    if explicit_template:
        kwargs["template"] = explicit_template
    if explicit_layout:
        kwargs["layout_mode"] = explicit_layout
    if explicit_theme:
        kwargs["theme"] = explicit_theme
    if getattr(args, "output_basename", None):
        kwargs["output_basename"] = args.output_basename
    hook = HookConfig()
    if getattr(args, "hook_headline", None) is not None:
        hook.headline = args.hook_headline
    if getattr(args, "hook_subtext", None) is not None:
        hook.subtext = args.hook_subtext
    if getattr(args, "hook_duration", None) is not None:
        hook.duration_sec = args.hook_duration
    kwargs["hook"] = hook
    crop_values = {
        key: getattr(args, f"watermark_{key}", None)
        for key in ("top", "bottom", "left", "right")
    }
    if any(value is not None for value in crop_values.values()):
        current = WatermarkCrop()
        for key, value in crop_values.items():
            if value is not None:
                setattr(current, key, value)
        kwargs["watermark_crop"] = current
    if getattr(args, "cuts", None):
        kwargs["cuts"] = _parse_cuts(args.cuts, 0.0)
    kwargs["audio"] = AudioConfig()
    spec = EditSpec(**kwargs)
    normalized, _tpl = apply_template_rules(
        spec,
        template_id=explicit_template,
        explicit_layout=bool(explicit_layout),
        explicit_theme=bool(explicit_theme),
    )
    return normalized


def cmd_prep(args: argparse.Namespace) -> int:
    spec = _spec_from_args(args)
    prepare_spec(
        spec,
        transcribe=not args.skip_transcribe,
        auto_clip=bool(getattr(args, "auto_clip", False)),
        auto_jump_cuts=bool(getattr(args, "auto_jump_cuts", False)),
    )
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    spec = EditSpec.model_validate_json(Path(args.spec).read_text(encoding="utf-8"))
    if args.engine:
        spec.engine = args.engine
    if getattr(args, "template", None):
        spec, _tpl = apply_template_rules(spec, template_id=args.template)
    out = render_spec(spec, strict=bool(getattr(args, "strict", False)))
    qc_video(out, spec.resolved_basename())
    return 0


def cmd_list_templates(args: argparse.Namespace) -> int:
    templates = list_templates()
    if getattr(args, "json", False):
        print(json.dumps(templates, indent=2))
        return 0
    for tpl in templates:
        motion = tpl["motion"]
        caps = tpl["captions"]
        print(f"- {tpl['id']} ({tpl['name']})")
        print(f"    Best for : {tpl['recommended_for']}")
        print(
            f"    Rules    : layout={tpl['layout_mode']} | motion={motion['camera_motion']} | "
            f"fps={motion['fps']} | min_cut={motion['min_segment_sec']}s | max_zoom={motion['max_zoom']}x"
        )
        print(
            f"    Captions : {caps['font_name']} {caps['font_size']}px | accent={caps['accent_hex']} | "
            f"margins=L{caps['margin_l']}/R{caps['margin_r']}/V{caps['margin_v']}"
        )
    return 0


def cmd_remix_hook(args: argparse.Namespace) -> int:
    base_spec = EditSpec.model_validate_json(Path(args.spec).read_text(encoding="utf-8"))
    plan = build_remix_spec(
        base_spec,
        variant=args.variant,
        hook_headline=args.hook_headline,
        hook_subtext=args.hook_subtext,
        hook_duration=args.hook_duration,
        hook_audio_path=args.hook_audio,
        replace_until_sec=args.replace_until_sec,
        specs_dir=SPECS_DIR,
        work_dir=WORK_DIR,
        strict=bool(args.strict),
    )
    print(f"[remix-hook] mode={plan.mode} variant={plan.variant} delta={plan.delta_sec:+.3f}s")
    print(f"[remix-hook] cloned spec -> {plan.spec_path}")
    print(plan.lint_report.format_summary())
    if not plan.lint_report.ok:
        raise RuntimeError(f"Remix spec failed editorial linter:\n{plan.lint_report.format_summary()}")

    if base_spec.engine == "pulsecut":
        from editor.pipeline.pulsecut_engine import (
            PulsecutAgent,
            project_path_for,
            render_with_pulsecut,
        )

        base_project_path = project_path_for(base_spec)
        if not base_project_path.is_file():
            raise RuntimeError(
                f"PulseCut project not found: {base_project_path}. Render the base spec first."
            )
        variant_project = project_path_for(plan.spec)
        with PulsecutAgent() as agent:
            project = json.loads(base_project_path.read_text(encoding="utf-8"))
            project = agent.tool("pulsecut_mutate_hook", {
                "project": project,
                "headline": plan.spec.hook.headline,
                "subtext": plan.spec.hook.subtext,
                "duration_sec": plan.spec.hook.duration_sec,
            })
            if plan.mode == "spoken_splice" and abs(plan.delta_sec) > 1e-6:
                project = agent.tool("pulsecut_shift", {
                    "project": project, "delta": plan.delta_sec,
                })
        out = render_with_pulsecut(plan.spec, READY_DIR / f"{plan.spec.resolved_basename()}.mp4", variant_project, existing_project=project)
        print(f"[remix-hook] pulsecut project -> {variant_project}")
        qc_video(out, plan.spec.resolved_basename())
        return 0

    if args.skip_render:
        return 0
    out = render_spec(plan.spec, strict=bool(args.strict))
    qc_video(out, plan.spec.resolved_basename())
    return 0


def cmd_qc(args: argparse.Namespace) -> int:
    qc_video(Path(args.video), args.basename)
    return 0


def cmd_run_all(args: argparse.Namespace) -> int:
    spec = _spec_from_args(args)
    if args.engine:
        spec.engine = args.engine
    if args.quality:
        spec.quality = args.quality
    prepare_spec(
        spec,
        transcribe=not args.skip_transcribe,
        auto_clip=bool(getattr(args, "auto_clip", False)),
        auto_jump_cuts=bool(getattr(args, "auto_jump_cuts", False)),
    )
    out = render_spec(spec, strict=bool(getattr(args, "strict", False)))
    qc_video(out, spec.resolved_basename())
    return 0


def cmd_find_clips(args: argparse.Namespace) -> int:
    from editor.pipeline.clip_finder import find_best_clips
    from editor.pipeline.transcribe import transcribe_words

    source = Path(args.source)
    if not source.is_file():
        raise FileNotFoundError(f"Source file not found: {source}")
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    audio = WORK_DIR / f"{source.stem}_findclips.m4a"
    media_tools.extract_normalized_audio(source, audio)
    words = transcribe_words(audio)
    result = find_best_clips(
        words,
        min_duration_sec=args.min_duration,
        max_duration_sec=args.max_duration,
        top_k=args.top_k,
    )
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    candidates = result.get("candidates") or []
    print(f"[find-clips] scored {result.get('total_windows_scored', 0)} windows; top {len(candidates)}:")
    for idx, c in enumerate(candidates, start=1):
        print(
            f"  #{idx} [{c['start']:.1f}s -> {c['end']:.1f}s] score={c['score']}/100 "
            f"wps={c['wps']} cuts={len(c['cuts'])} hook=\"{c['suggested_hook']}\""
        )
        if c.get("reasons"):
            print(f"      reasons: {', '.join(c['reasons'])}")
    return 0


def cmd_hf_catalog(args: argparse.Namespace) -> int:
    check_node_version()
    cwd = HF_DIR / "blocks"
    cwd.mkdir(parents=True, exist_ok=True)
    if args.add:
        cmd = [_npx_bin(), "hyperframes", "add", args.add, "--no-clipboard"]
    else:
        query = args.query or " ".join(args.words)
        cmd = [_npx_bin(), "hyperframes", "catalog", "--query", query or "captions"]
        if args.json:
            cmd.append("--json")
    result = subprocess.run(cmd, cwd=str(cwd))
    return result.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Dual-engine Shorts editor")
    sub = parser.add_subparsers(dest="command", required=True)

    prep = sub.add_parser("prep", help="Prepare media and write EditSpec JSON")
    _common_prep_args(prep)
    prep.set_defaults(func=cmd_prep)

    render = sub.add_parser("render", help="Render an EditSpec and generate its contact sheet")
    render.add_argument("--spec", required=True)
    render.add_argument("--engine", choices=["hyperframes", "remotion", "pulsecut"], default=None)
    render.add_argument("--template", choices=list(TEMPLATE_IDS), default=None)
    render.add_argument("--strict", action="store_true", help="Fail render on editorial linter warnings")
    render.set_defaults(func=cmd_render)

    list_tpl = sub.add_parser(
        "list-templates",
        help="List all predefined Reels/Shorts templates and their deterministic smoothness rules",
    )
    list_tpl.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    list_tpl.set_defaults(func=cmd_list_templates)

    remix = sub.add_parser(
        "remix-hook",
        help="Clone a winning EditSpec with a new visual hook card or spliced spoken hook",
    )
    remix.add_argument("--spec", required=True, help="Path to existing EditSpec JSON")
    remix.add_argument("--variant", required=True, help="Variant suffix, e.g. vB or vC")
    remix.add_argument("--hook-headline", required=True, help="New hook headline (<= 9 words)")
    remix.add_argument("--hook-subtext", default=None, help="Optional replacement hook subtext")
    remix.add_argument("--hook-duration", type=float, default=None, help="Hook hold seconds (recommended 2.2-3.5)")
    remix.add_argument("--hook-audio", default=None, help="Optional new spoken hook audio file (Mode B)")
    remix.add_argument("--replace-until-sec", type=float, default=None, help="Body start timestamp B in seconds (Mode B)")
    remix.add_argument("--strict", action="store_true", help="Fail on linter warnings")
    remix.add_argument("--skip-render", action="store_true", help="Write remixed spec + lint without rendering")
    remix.set_defaults(func=cmd_remix_hook)

    qc = sub.add_parser("qc", help="Generate a contact sheet for any MP4")
    qc.add_argument("--video", required=True)
    qc.add_argument("--basename", default=None)
    qc.set_defaults(func=cmd_qc)

    run_all = sub.add_parser("run-all", help="prep -> render -> qc")
    _common_prep_args(run_all)
    run_all.set_defaults(func=cmd_run_all)

    find_clips_cmd = sub.add_parser(
        "find-clips",
        help="Transcribe a podcast/source video and rank the best 22-55s Shorts segments",
    )
    find_clips_cmd.add_argument("--source", required=True, help="Source video or audio file path")
    find_clips_cmd.add_argument("--min-duration", type=float, default=22.0)
    find_clips_cmd.add_argument("--max-duration", type=float, default=55.0)
    find_clips_cmd.add_argument("--top-k", type=int, default=5)
    find_clips_cmd.add_argument("--json", action="store_true", help="Output raw JSON candidates")
    find_clips_cmd.set_defaults(func=cmd_find_clips)

    catalog = sub.add_parser("hf-catalog", help="Search/install HyperFrames registry blocks")
    catalog.add_argument("--query", default=None)
    catalog.add_argument("--add", default=None)
    catalog.add_argument("--json", action="store_true")
    catalog.add_argument("words", nargs="*")
    catalog.set_defaults(func=cmd_hf_catalog)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return int(args.func(args) or 0)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
