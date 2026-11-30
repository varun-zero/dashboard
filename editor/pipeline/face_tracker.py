"""OpenCV Haar face tracking for deterministic 9:16 crop paths."""
from __future__ import annotations

from pathlib import Path

import cv2

ALPHA = 0.12  # exponential smoothing factor
MAX_SAMPLES = 32


def track_face_centers(video_path: str | Path, max_samples: int = MAX_SAMPLES) -> list[tuple[float, float, float]]:
    """Return (time_sec, center_x_px, smoothed_center_x_px) samples."""
    path = Path(video_path)
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open video for face tracking: {path}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920.0
    duration = frame_count / fps if fps else 0.0
    stride = max(1, int(frame_count / max_samples)) if frame_count else 1

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(str(cascade_path))

    samples: list[tuple[float, float, float]] = []
    smoothed = width / 2.0
    index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index % stride == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
            )
            if len(faces):
                x, _y, w, _h = max(faces, key=lambda box: box[2] * box[3])
                raw_center = float(x + w / 2.0)
            else:
                raw_center = smoothed
            smoothed = ALPHA * raw_center + (1.0 - ALPHA) * smoothed
            samples.append((index / fps, raw_center, smoothed))
        index += 1
    capture.release()

    if not samples:
        samples.append((0.0, width / 2.0, width / 2.0))
    return samples


def crop_x_expression(
    video_path: str | Path,
    source_width: int,
    source_height: int,
    duration: float,
    center_fraction: float = 0.45,
) -> str:
    """Build an ffmpeg-compatible x expression for a 9:16 moving crop.

    The crop window is centered on the smoothed face X position, biased
    slightly toward center-left so the head stays inside the 840x960 safe
    box and never drifts into YouTube's right 192px icon rail.
    """
    crop_width = min(source_width, max(2, int(source_height * 9 / 16 / 2) * 2))
    samples = track_face_centers(video_path)
    if not samples:
        return "(iw-ow)/2"

    fraction = min(0.6, max(0.3, center_fraction))
    max_x = float(max(0, source_width - crop_width))
    points: list[tuple[float, float]] = []
    for time_sec, _raw, smooth in samples:
        x = smooth - crop_width * fraction
        x = max(0.0, min(max_x, x))
        points.append((time_sec, round(x, 1)))

    # Keep the expression manageable while preserving the smoothed trajectory.
    if len(points) > MAX_SAMPLES:
        step = len(points) / MAX_SAMPLES
        points = [points[int(i * step)] for i in range(MAX_SAMPLES)]

    expr = f"{points[-1][1]:.1f}"
    for time_sec, x in reversed(points[:-1]):
        expr = f"if(lt(t,{time_sec:.3f}),{x:.1f},{expr})"
    return expr
