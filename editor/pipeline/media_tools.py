"""FFmpeg-backed media preparation shared by both render engines.

No API quota is spent here: everything is local ffmpeg/ffprobe work.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from editor.pipeline.spec_schema import CutSegment, EditSpec, WatermarkCrop


def _bin(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} is not installed or not on PATH.")
    return found


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg command failed ({result.returncode}):\n{result.stderr[-4000:]}"
        )


def probe_media(path: str | Path) -> dict:
    """Return width / height / duration / fps / has_audio for a media file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")
    cmd = [
        _bin("ffprobe"), "-v", "error", "-of", "json",
        "-show_entries",
        "stream=index,codec_type,width,height,r_frame_rate:format=duration",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr[-2000:]}")
    data = json.loads(result.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if video is None:
        raise RuntimeError(f"No video stream found in {path}")
    try:
        fps = float(video.get("r_frame_rate", "30/1").split("/")[0]) / max(
            1.0, float(video.get("r_frame_rate", "30/1").split("/")[1])
        )
    except (ValueError, IndexError):
        fps = 30.0
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "duration_sec": round(float((data.get("format") or {}).get("duration") or 0), 3),
        "fps": round(fps, 3),
        "has_audio": audio is not None,
    }


def build_cut_filtergraph(
    usable: list[CutSegment],
    *,
    width: int,
    height: int,
    has_audio: bool,
) -> str:
    """Build the FFmpeg filter_complex graph for trimming, optional punch-in zoom, and concat."""
    parts: list[str] = []
    even_w = max(2, (int(width) // 2) * 2) if width > 0 else 0
    even_h = max(2, (int(height) // 2) * 2) if height > 0 else 0

    for idx, cut in enumerate(usable):
        zoom = float(cut.zoom or 1.0)
        zoom_chain = ""
        if zoom > 1.001 and even_w > 0 and even_h > 0:
            crop_w = max(2, (int(even_w / zoom) // 2) * 2)
            crop_h = max(2, (int(even_h / zoom) // 2) * 2)
            zoom_chain = f",crop={crop_w}:{crop_h},scale={even_w}:{even_h}:flags=lanczos,setsar=1"
        elif even_w > 0 and even_h > 0 and any(float(c.zoom or 1.0) > 1.001 for c in usable):
            zoom_chain = ",setsar=1"

        duration = max(0.02, float(cut.end_sec) - float(cut.start_sec))
        fade_out_start = max(0.0, duration - 0.015)
        parts.append(
            f"[0:v]trim=start={cut.start_sec:.3f}:end={cut.end_sec:.3f},"
            f"setpts=PTS-STARTPTS,fps=30{zoom_chain}[v{idx}]"
        )
        if has_audio:
            # 15ms micro-fades on each segment prevent jump-cut waveform clicks.
            parts.append(
                f"[0:a]atrim=start={cut.start_sec:.3f}:end={cut.end_sec:.3f},"
                f"asetpts=PTS-STARTPTS,aresample=48000,"
                f"afade=t=in:d=0.015,"
                f"afade=t=out:st={fade_out_start:.3f}:d=0.015[a{idx}]"
            )

    concat_inputs = "".join(
        f"[v{i}]" + (f"[a{i}]" if has_audio else "")
        for i in range(len(usable))
    )
    if has_audio:
        parts.append(f"{concat_inputs}concat=n={len(usable)}:v=1:a=1[outv][outa]")
    else:
        parts.append(f"{concat_inputs}concat=n={len(usable)}:v=1:a=0[outv]")
    return ";".join(parts)


def build_cut_concat(
    video_path: str | Path,
    cuts: list[CutSegment],
    out_path: str | Path,
    source_duration: float | None = None,
) -> Path:
    """Trim, apply optional per-segment punch-in zoom, and concatenate source segments."""
    video_path = Path(video_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    info = probe_media(video_path)
    duration = source_duration or info["duration_sec"]

    usable: list[CutSegment] = []
    for cut in cuts:
        start = max(0.0, float(cut.start_sec))
        end = min(float(cut.end_sec), duration)
        if end - start >= 0.2:
            usable.append(CutSegment(start_sec=start, end_sec=end, zoom=cut.zoom))
    if not usable:
        usable = [CutSegment(start_sec=0.0, end_sec=max(duration, 1.0))]

    # Always run the frame-accurate single-pass graph: never -c copy or a
    # concat demuxer shortcut, which produce stuttery keyframe-boundary cuts.
    graph = build_cut_filtergraph(
        usable,
        width=int(info.get("width") or 0),
        height=int(info.get("height") or 0),
        has_audio=bool(info["has_audio"]),
    )
    cmd = [_bin("ffmpeg"), "-y", "-i", str(video_path), "-filter_complex", graph, "-map", "[outv]"]
    if info["has_audio"]:
        cmd += ["-map", "[outa]"]
    cmd += [
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", "30", "-g", "30", "-bf", "2",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", str(out_path),
    ]
    _run(cmd)
    return out_path


def _crop_filter(crop: WatermarkCrop) -> str:
    values = (crop.top, crop.bottom, crop.left, crop.right)
    if not any(values):
        return ""
    return f"crop=iw-{max(0, crop.left) + max(0, crop.right)}:ih-{max(0, crop.top) + max(0, crop.bottom)}:{max(0, crop.left)}:{max(0, crop.top)},"


def _base_chains(
    spec: EditSpec,
    source_label: str = "0:v",
    input_video: Path | None = None,
) -> tuple[str, str]:
    """Build the video filter fragments for the chosen 9:16 layout."""
    crop = _crop_filter(spec.watermark_crop)
    mode = spec.layout_mode
    if mode == "full_vertical":
        chain = (
            f"[{source_label}]{crop}"
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[outv]"
        )
        return chain, "[outv]"

    if mode == "blurred_backdrop":
        chain = (
            f"[{source_label}]{crop}split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=34[bgblur];"
            "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fgfit];"
            "[bgblur][fgfit]overlay=(W-w)/2:(H-h)/2[outv]"
        )
        return chain, "[outv]"

    if mode == "split_screen":
        secondary = spec.secondary_video_path
        if secondary and Path(secondary).is_file():
            chain = (
                f"[{source_label}]{crop}scale=1080:958:force_original_aspect_ratio=increase,"
                "crop=1080:958[top];"
                "[1:v]scale=1080:958:force_original_aspect_ratio=increase,"
                "crop=1080:958[bottom];"
                "[top][bottom]vstack=inputs=2,drawbox=x=0:y=958:w=1080:h=4:color=black:t=fill[outv]"
            )
        else:
            chain = (
                f"[{source_label}]{crop}split=2[sa][sb];"
                "[sa]scale=1080:958:force_original_aspect_ratio=increase,"
                "crop=1080:958[top];"
                "[sb]scale=1080:958:force_original_aspect_ratio=increase,"
                "crop=1080:958[bottom];"
                "[top][bottom]vstack=inputs=2,drawbox=x=0:y=958:w=1080:h=4:color=black:t=fill[outv]"
            )
        return chain, "[outv]"

    # face_track: dynamic 9:16 crop guided by the smoothed face path from face_tracker.
    from editor.pipeline.face_tracker import crop_x_expression

    track_source = input_video or Path(spec.prepared_video_path or spec.source_video_path)
    info = probe_media(track_source)
    eff_w = max(2, info["width"] - max(0, spec.watermark_crop.left) - max(0, spec.watermark_crop.right))
    eff_h = max(2, info["height"] - max(0, spec.watermark_crop.top) - max(0, spec.watermark_crop.bottom))
    crop_w = min(eff_w, max(2, int(eff_h * 9 / 16 / 2) * 2))
    crop_h = eff_h
    # Center the 9:16 crop horizontally on the detected face X-center
    # (compensating for any watermark left-crop applied earlier in the chain).
    try:
        expression = crop_x_expression(
            track_source,
            source_width=eff_w,
            source_height=eff_h,
            duration=info["duration_sec"],
            center_fraction=0.5,
            crop_left=max(0, spec.watermark_crop.left),
        )
    except Exception:
        expression = "(iw-ow)/2"
    chain = (
        f"[{source_label}]{crop}crop={crop_w}:{crop_h}:x='{expression}':y=0,"
        "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[outv]"
    )
    return chain, "[outv]"


def reframe_and_normalize(
    spec: EditSpec,
    input_video: str | Path,
    out_video: str | Path,
    lufs: float | None = None,
) -> Path:
    """Reframe to 1080x1920 and normalize loudness to the spec's target LUFS."""
    input_video = Path(input_video)
    out_video = Path(out_video)
    out_video.parent.mkdir(parents=True, exist_ok=True)
    target = spec.audio.normalize_lufs if lufs is None else lufs

    info = probe_media(input_video)
    chain, output_label = _base_chains(spec, input_video=input_video)
    has_audio = info["has_audio"]

    cmd = [_bin("ffmpeg"), "-y", "-i", str(input_video)]
    if spec.layout_mode == "split_screen" and spec.secondary_video_path and Path(spec.secondary_video_path).is_file():
        cmd += ["-i", str(spec.secondary_video_path)]
    cmd += ["-filter_complex", chain, "-map", output_label]
    if has_audio:
        cmd += [
            "-map", "0:a:0",
            "-af", f"loudnorm=I={target}:TP=-1.5:LRA=11,aresample=48000",
        ]
    cmd += [
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", "30", "-g", "30", "-bf", "2",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", str(max(spec.duration_sec, 0.1)),
        "-movflags", "+faststart", str(out_video),
    ]
    _run(cmd)
    return out_video


def extract_normalized_audio(video_path: str | Path, out_m4a: str | Path, lufs: float = -14.0) -> Path:
    """Create the separate normalized audio track HyperFrames mounts beside muted video."""
    video_path = Path(video_path)
    out_m4a = Path(out_m4a)
    out_m4a.parent.mkdir(parents=True, exist_ok=True)
    if probe_media(video_path)["has_audio"]:
        cmd = [
            _bin("ffmpeg"), "-y", "-i", str(video_path), "-vn",
            "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_m4a),
        ]
    else:
        duration = probe_media(video_path)["duration_sec"]
        cmd = [
            _bin("ffmpeg"), "-y", "-f", "lavfi", "-t", f"{max(duration, 0.1):.3f}",
            "-i", "anullsrc=r=48000:cl=stereo", "-c:a", "aac", "-b:a", "128k", str(out_m4a),
        ]
    _run(cmd)
    return out_m4a


def mix_audio_with_sfx(voice_audio_path: str | Path, spec: EditSpec, out_m4a: str | Path) -> Path:
    """Mix voice track with optional confined music bed and SFX cues, normalized to -14 LUFS."""
    from editor.pipeline.audio_mixer import mix_audio_with_sfx as _mix_sfx

    out_path, _validation = _mix_sfx(voice_audio_path, spec, out_m4a)
    return out_path
