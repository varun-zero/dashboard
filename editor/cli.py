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
from editor.pipeline.hyperframes_engine import (  # noqa: E402
    HF_DIR,
    check_node_version,
    render_with_hyperframes,
)
from editor.pipeline.remotion_engine import render_with_remotion  # noqa: E402
from editor.pipeline.spec_schema import (  # noqa: E402
    CutSegment,
    EditSpec,
    HookConfig,
    WatermarkCrop,
    AudioConfig,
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


def prepare_spec(spec: EditSpec, transcribe: bool = True) -> EditSpec:
    """Trim, reframe, normalize, split audio, transcribe, and persist EditSpec."""
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    basename = spec.resolved_basename()

    source = Path(spec.source_video_path)
    if not source.is_file():
        raise FileNotFoundError(f"Source video not found: {source}")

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


def render_spec(spec: EditSpec) -> Path:
    READY_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = READY_DIR / f"{spec.resolved_basename()}.mp4"
    if spec.engine == "remotion":
        render_with_remotion(spec, out_mp4)
    else:
        render_with_hyperframes(spec, out_mp4)
    print(f"[render] {spec.engine} -> {out_mp4}")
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
    parser.add_argument("--engine", choices=["hyperframes", "remotion"], default=None)
    parser.add_argument("--quality", choices=["draft", "delivery", "high"], default=None)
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
    parser.add_argument("--output-basename", default=None)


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
    if getattr(args, "quality", None):
        kwargs["quality"] = args.quality
    if getattr(args, "layout", None):
        kwargs["layout_mode"] = args.layout
    if getattr(args, "theme", None):
        kwargs["theme"] = args.theme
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
    return EditSpec(**kwargs)


def cmd_prep(args: argparse.Namespace) -> int:
    spec = _spec_from_args(args)
    prepare_spec(spec, transcribe=not args.skip_transcribe)
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    spec = EditSpec.model_validate_json(Path(args.spec).read_text(encoding="utf-8"))
    if args.engine:
        spec.engine = args.engine
    out = render_spec(spec)
    qc_video(out, spec.resolved_basename())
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
    prepare_spec(spec, transcribe=not args.skip_transcribe)
    out = render_spec(spec)
    qc_video(out, spec.resolved_basename())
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
    render.add_argument("--engine", choices=["hyperframes", "remotion"], default=None)
    render.set_defaults(func=cmd_render)

    qc = sub.add_parser("qc", help="Generate a contact sheet for any MP4")
    qc.add_argument("--video", required=True)
    qc.add_argument("--basename", default=None)
    qc.set_defaults(func=cmd_qc)

    run_all = sub.add_parser("run-all", help="prep -> render -> qc")
    _common_prep_args(run_all)
    run_all.set_defaults(func=cmd_run_all)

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
