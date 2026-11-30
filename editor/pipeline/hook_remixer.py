"""Zero-cost Hook A/B Variant Remaker (Mode A visual card swap, Mode B spoken splice)."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from editor.pipeline.spec_linter import LintReport, lint_spec
from editor.pipeline.spec_schema import EditSpec, SfxCue, WordTimestamp

ROOT_DIR = Path(__file__).resolve().parents[2]
SPECS_DIR = ROOT_DIR / "editor" / "specs"
WORK_DIR = ROOT_DIR / "editor" / "work"
READY_DIR = ROOT_DIR / "storage" / "ready_edits"

VARIANT_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
NATURAL_HOOK_PAUSE_SEC = 0.25


@dataclass
class RemixPlan:
    mode: str  # "visual_swap" | "spoken_splice"
    variant: str
    spec_path: Path
    spec: EditSpec
    delta_sec: float
    lint_report: LintReport


def validate_variant_tag(variant: str) -> str:
    cleaned = (variant or "").strip()
    if not VARIANT_RE.match(cleaned):
        raise ValueError(
            "Invalid --variant tag: use 1-32 alphanumeric, hyphen, or underscore characters (e.g. vB, hook2)."
        )
    return cleaned


def probe_audio_duration(audio_path: str | Path) -> float:
    """Return duration in seconds for an audio file via ffprobe."""
    path = Path(audio_path)
    if not path.is_file():
        raise FileNotFoundError(f"Hook audio file not found: {path}")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is not installed or not on PATH.")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {res.stderr[-1500:]}")
    try:
        dur = float((res.stdout or "0").strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not parse audio duration for {path}") from exc
    if dur <= 0.05:
        raise ValueError(f"Hook audio is too short ({dur:.3f}s): {path}")
    return round(dur, 3)


def build_spoken_hook_splice_filtergraph(
    replace_until_sec: float,
    *,
    pause_sec: float = NATURAL_HOOK_PAUSE_SEC,
    normalize_lufs: float = -14.0,
) -> str:
    """Build deterministic FFmpeg filtergraph to splice [new_hook + pause] + [orig_audio from B]."""
    b = max(0.0, float(replace_until_sec))
    pause = max(0.0, float(pause_sec))
    return (
        f"[0:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"apad=pad_dur={pause:.3f}[nh];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"atrim=start={b:.3f},asetpts=PTS-STARTPTS[body];"
        f"[nh][body]concat=n=2:v=0:a=1,"
        f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=11[outa]"
    )


def shift_body_timings(
    captions: Sequence[WordTimestamp],
    sfx_cues: Sequence[SfxCue],
    *,
    replace_until_sec: float,
    new_hook_duration_sec: float,
    pause_sec: float = NATURAL_HOOK_PAUSE_SEC,
    new_hook_words: Sequence[WordTimestamp] | None = None,
) -> tuple[list[WordTimestamp], list[SfxCue], float]:
    """Shift body captions & SFX timestamps by delta = (H + pause) - B cleanly.

    Words and SFX cues before `replace_until_sec` (B) are replaced by the new hook
    segment; all body words and SFX cues at or after B are shifted by `delta`.
    """
    b = max(0.0, float(replace_until_sec))
    h_eff = round(float(new_hook_duration_sec) + max(0.0, float(pause_sec)), 3)
    delta = round(h_eff - b, 3)

    merged_words: list[WordTimestamp] = []
    if new_hook_words:
        for w in new_hook_words:
            start = round(max(0.0, float(w.start)), 3)
            end = round(max(start + 0.05, min(float(w.end), h_eff)), 3)
            merged_words.append(WordTimestamp(word=w.word, start=start, end=end))

    for w in captions:
        if float(w.start) >= b - 1e-6:
            shifted_start = round(max(h_eff, float(w.start) + delta), 3)
            shifted_end = round(max(shifted_start + 0.05, float(w.end) + delta), 3)
            merged_words.append(WordTimestamp(word=w.word, start=shifted_start, end=shifted_end))

    shifted_sfx: list[SfxCue] = []
    for cue in sfx_cues:
        if float(cue.at_sec) >= b - 1e-6:
            shifted_at = round(max(h_eff, float(cue.at_sec) + delta), 3)
            shifted_sfx.append(cue.model_copy(update={"at_sec": shifted_at}))

    return merged_words, shifted_sfx, delta


def splice_spoken_hook_audio(
    new_hook_audio: Path,
    original_audio: Path,
    out_audio: Path,
    *,
    replace_until_sec: float,
    pause_sec: float = NATURAL_HOOK_PAUSE_SEC,
    normalize_lufs: float = -14.0,
) -> Path:
    """Execute FFmpeg splice of [new_hook_audio + pause] with [original_audio from B]."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    fg = build_spoken_hook_splice_filtergraph(
        replace_until_sec, pause_sec=pause_sec, normalize_lufs=normalize_lufs
    )
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(new_hook_audio),
        "-i",
        str(original_audio),
        "-filter_complex",
        fg,
        "-map",
        "[outa]",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out_audio),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg spoken hook splice failed ({res.returncode}):\n{res.stderr[-3000:]}")
    return out_audio


def sync_video_to_spliced_duration(
    prepared_video: Path,
    out_video: Path,
    *,
    replace_until_sec: float,
    effective_hook_duration: float,
    target_duration: float,
    fps: int = 30,
) -> Path:
    """Adjust opening video segment speed smoothly so video matches spliced audio without frozen frames."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    out_video.parent.mkdir(parents=True, exist_ok=True)
    b = max(0.2, float(replace_until_sec))
    h_eff = max(0.2, float(effective_hook_duration))
    ratio = h_eff / b
    # Gently adjust opening segment PTS to match new hook audio length (no frozen frames),
    # then keep the entire body video segment verbatim from B onward!
    fg = (
        f"[0:v]trim=start=0:end={b:.3f},setpts=({ratio:.6f})*(PTS-STARTPTS)[vhook];"
        f"[0:v]trim=start={b:.3f},setpts=PTS-STARTPTS[vbody];"
        f"[vhook][vbody]concat=n=2:v=1:a=0,fps={int(fps)}[outv]"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(prepared_video),
        "-filter_complex",
        fg,
        "-map",
        "[outv]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-t",
        f"{max(target_duration, 0.5):.3f}",
        "-movflags",
        "+faststart",
        str(out_video),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg video sync failed ({res.returncode}):\n{res.stderr[-3000:]}")
    return out_video


def build_remix_spec(
    base_spec: EditSpec,
    *,
    variant: str,
    hook_headline: str,
    hook_subtext: str | None = None,
    hook_duration: float | None = None,
    hook_audio_path: str | Path | None = None,
    replace_until_sec: float | None = None,
    specs_dir: Path = SPECS_DIR,
    work_dir: Path = WORK_DIR,
    strict: bool = False,
    pause_sec: float = NATURAL_HOOK_PAUSE_SEC,
    probe_fn: Callable[[str | Path], float] = probe_audio_duration,
    transcribe_fn: Callable[[str | Path], list[WordTimestamp]] | None = None,
    splice_audio_fn: Callable[..., Path] = splice_spoken_hook_audio,
    sync_video_fn: Callable[..., Path] = sync_video_to_spliced_duration,
    execute_media_ops: bool = True,
) -> RemixPlan:
    """Clone an EditSpec into a Hook A/B variant (Mode A visual swap or Mode B spoken splice)."""
    safe_variant = validate_variant_tag(variant)
    new_basename = f"{base_spec.channel_slug}_{base_spec.lead_id}_{safe_variant}"
    new_spec = base_spec.model_copy(deep=True)
    new_spec.output_basename = new_basename
    new_spec.hook.headline = hook_headline.strip()
    if hook_subtext is not None:
        new_spec.hook.subtext = hook_subtext.strip()
    if hook_duration is not None:
        new_spec.hook.duration_sec = round(float(hook_duration), 3)

    mode = "visual_swap"
    delta_sec = 0.0

    if hook_audio_path is not None:
        mode = "spoken_splice"
        if replace_until_sec is None or float(replace_until_sec) <= 0:
            raise ValueError("--replace-until-sec (B > 0) is required when --hook-audio is provided.")
        b_sec = round(float(replace_until_sec), 3)
        hook_dur = round(float(probe_fn(hook_audio_path)), 3)
        effective_h = round(hook_dur + max(0.0, float(pause_sec)), 3)

        new_hook_words: list[WordTimestamp] = []
        if transcribe_fn is not None:
            new_hook_words = list(transcribe_fn(hook_audio_path))
        else:
            try:
                from editor.pipeline.transcribe import transcribe_words

                new_hook_words = transcribe_words(hook_audio_path)
            except Exception:
                new_hook_words = []

        shifted_captions, shifted_sfx, delta_sec = shift_body_timings(
            base_spec.captions,
            base_spec.audio_mix.sfx_cues,
            replace_until_sec=b_sec,
            new_hook_duration_sec=hook_dur,
            pause_sec=pause_sec,
            new_hook_words=new_hook_words,
        )
        new_spec.captions = shifted_captions
        new_spec.audio_mix.sfx_cues = shifted_sfx
        if base_spec.duration_sec > 0:
            new_spec.duration_sec = round(max(effective_h, base_spec.duration_sec + delta_sec), 3)
        if hook_duration is None:
            # Default hook visual hold cleanly within 2.2s-3.5s around spoken hook
            new_spec.hook.duration_sec = round(max(2.2, min(3.5, effective_h)), 3)

        if execute_media_ops:
            orig_audio = Path(base_spec.prepared_audio_path or "")
            if not orig_audio.is_file():
                raise FileNotFoundError(
                    f"Base spec prepared_audio_path not found for Mode B splice: {orig_audio}"
                )
            work_dir.mkdir(parents=True, exist_ok=True)
            spliced_audio = work_dir / f"{new_basename}_audio.m4a"
            splice_audio_fn(
                Path(hook_audio_path),
                orig_audio,
                spliced_audio,
                replace_until_sec=b_sec,
                pause_sec=pause_sec,
                normalize_lufs=base_spec.audio.normalize_lufs,
            )
            new_spec.prepared_audio_path = str(spliced_audio)

            if abs(delta_sec) > 0.05 and base_spec.prepared_video_path:
                orig_video = Path(base_spec.prepared_video_path)
                if orig_video.is_file():
                    synced_video = work_dir / f"{new_basename}_prepared.mp4"
                    sync_video_fn(
                        orig_video,
                        synced_video,
                        replace_until_sec=b_sec,
                        effective_hook_duration=effective_h,
                        target_duration=new_spec.duration_sec or effective_h,
                        fps=base_spec.fps,
                    )
                    new_spec.prepared_video_path = str(synced_video)

    lint_report = lint_spec(new_spec, strict=strict)
    specs_dir.mkdir(parents=True, exist_ok=True)
    spec_path = specs_dir / f"{new_basename}.json"
    spec_path.write_text(new_spec.model_dump_json(indent=2), encoding="utf-8")

    return RemixPlan(
        mode=mode,
        variant=safe_variant,
        spec_path=spec_path,
        spec=new_spec,
        delta_sec=delta_sec,
        lint_report=lint_report,
    )
