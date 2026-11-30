"""Local ffprobe-based inspection of edited clips. No network, no API quota."""
from __future__ import annotations

import json
import subprocess
from fractions import Fraction
from pathlib import Path

FFPROBE_TIMEOUT_SECONDS = 30


def _ffprobe(file_path: str) -> dict:
    if not Path(file_path).is_file():
        raise FileNotFoundError(f"Media file not found: {file_path}")
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames:format=duration,size",
        "-of", "json",
        file_path,
    ]
    try:
        out = subprocess.check_output(
            cmd,
            text=True,
            stderr=subprocess.PIPE,
            timeout=FFPROBE_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("ffprobe is not installed or not on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffprobe timed out after {FFPROBE_TIMEOUT_SECONDS}s.") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"ffprobe failed for {Path(file_path).name}: {exc.stderr.strip()}") from exc
    try:
        return json.loads(out)
    except json.JSONDecodeError as exc:
        raise RuntimeError("ffprobe returned invalid JSON.") from exc


def _fps(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return round(float(Fraction(raw)), 2)
    except (ValueError, ZeroDivisionError):
        return None


def inspect_media(file_path: str) -> dict:
    """Return width / height / duration / fps and Shorts eligibility."""
    data = _ffprobe(file_path)
    streams = data.get("streams") or []
    if not streams:
        raise RuntimeError(f"No video stream found in {Path(file_path).name}")
    stream = streams[0]
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    duration = float((data.get("format") or {}).get("duration") or 0)
    size_bytes = int((data.get("format") or {}).get("size") or 0)
    return {
        "width": width,
        "height": height,
        "duration_sec": round(duration, 2),
        "fps": _fps(stream.get("r_frame_rate")),
        "size_bytes": size_bytes,
        "is_short_eligible": height >= width and 0 < duration <= 180.0,
    }


def is_short_eligible(file_path: str) -> bool:
    return bool(inspect_media(file_path)["is_short_eligible"])
