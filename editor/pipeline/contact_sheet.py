"""Engine-agnostic 6-frame visual QC contact sheet with Shorts danger zones."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from editor.pipeline.media_tools import probe_media

CELL_W = 360
CELL_H = 640
LABEL_H = 28
COLS = 2
ROWS = 3

# Conservative YouTube Shorts mobile clearance on 1080x1920:
# top=288px (15%), bottom=672px (35%), left=48px (4.44%), right=192px (17.78%)
SAFE_TOP_PX = 288
SAFE_BOTTOM_PX = 672
SAFE_LEFT_PX = 48
SAFE_RIGHT_PX = 192
DANGER_TOP_PCT = SAFE_TOP_PX / 1920.0
DANGER_BOTTOM_PCT = SAFE_BOTTOM_PX / 1920.0
DANGER_LEFT_PCT = SAFE_LEFT_PX / 1080.0
DANGER_RIGHT_PCT = SAFE_RIGHT_PX / 1080.0


def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    return found


def frame_times(duration_sec: float) -> list[float]:
    candidates = [0.5, 2.0, 0.35 * duration_sec, 0.55 * duration_sec, 0.75 * duration_sec, 0.92 * duration_sec]
    times: list[float] = []
    for value in candidates:
        clamped = max(0.0, min(value, max(0.1, duration_sec - 0.06)))
        if all(abs(clamped - existing) > 0.05 for existing in times):
            times.append(round(clamped, 3))
    return times[:6]


def extract_frames(video_path: Path, times: list[float], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    for index, timestamp in enumerate(times):
        target = out_dir / f"frame_{index:02d}.jpg"
        cmd = [
            _ffmpeg(), "-y", "-ss", f"{timestamp:.3f}",
            "-i", str(video_path), "-frames:v", "1",
            "-vf", f"scale={CELL_W}:{CELL_H}:force_original_aspect_ratio=increase,crop={CELL_W}:{CELL_H}",
            "-q:v", "3", str(target),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not target.is_file():
            raise RuntimeError(f"Frame extraction failed at {timestamp}s: {result.stderr[-2000:]}")
        frames.append(target)
    return frames


def _font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ):
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _draw_zones(canvas: Image.Image, x_offset: int, y_offset: int, cell_w: int, cell_h: int) -> Image.Image:
    """Draw translucent red danger zones + amber safe-zone border on one cell."""
    overlay = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    top_h = round(cell_h * DANGER_TOP_PCT)
    bottom_h = round(cell_h * DANGER_BOTTOM_PCT)
    left_w = round(cell_w * DANGER_LEFT_PCT)
    right_w = round(cell_w * DANGER_RIGHT_PCT)
    draw.rectangle([0, 0, cell_w, top_h], fill=(244, 63, 94, 72))
    draw.rectangle([0, cell_h - bottom_h, cell_w, cell_h], fill=(244, 63, 94, 72))
    draw.rectangle([0, top_h, left_w, cell_h - bottom_h], fill=(244, 63, 94, 72))
    draw.rectangle([cell_w - right_w, top_h, cell_w, cell_h - bottom_h], fill=(244, 63, 94, 72))
    draw.rectangle(
        [left_w, top_h, cell_w - right_w, cell_h - bottom_h],
        outline=(245, 158, 11, 230), width=3,
    )
    composited = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    canvas.paste(composited, (x_offset, y_offset))
    return canvas


def build_contact_sheet(video_path: str | Path, out_jpg: str | Path, work_dir: str | Path | None = None) -> Path:
    video_path = Path(video_path)
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    info = probe_media(video_path)
    times = frame_times(info["duration_sec"])
    work = Path(work_dir) if work_dir else out_jpg.parent / ".qc_frames"
    frames = extract_frames(video_path, times, work)

    sheet_w = CELL_W * COLS
    sheet_h = (CELL_H + LABEL_H) * ROWS
    sheet = Image.new("RGB", (sheet_w, sheet_h), (15, 17, 21))
    font = _font(16)

    for index, frame_path in enumerate(frames):
        col, row = index % COLS, index // COLS
        x = col * CELL_W
        y = row * (CELL_H + LABEL_H)
        with Image.open(frame_path) as image:
            cell = image.convert("RGB").resize((CELL_W, CELL_H), Image.Resampling.LANCZOS)
        _draw_zones(cell, 0, 0, CELL_W, CELL_H)
        sheet.paste(cell, (x, y + LABEL_H))
        label = ImageDraw.Draw(sheet)
        label.rectangle([x, y, x + CELL_W, y + LABEL_H], fill=(22, 25, 32))
        label.text(
            (x + 8, y + 5),
            f"T{index + 1}  {times[index]:.2f}s  {CELL_W}x{CELL_H}",
            fill=(245, 158, 11), font=font,
        )
        label.rectangle([x, y, x + CELL_W - 1, y + CELL_H + LABEL_H - 1], outline=(38, 43, 54), width=1)

    sheet.save(out_jpg, quality=88, subsampling=0)
    return out_jpg
