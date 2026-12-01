"""OpenCV Haar face tracking for deterministic 9:16 crop paths."""
from __future__ import annotations

from pathlib import Path

ALPHA = 0.12  # exponential smoothing factor
MAX_SAMPLES = 32


def track_face_centers(video_path: str | Path, max_samples: int = MAX_SAMPLES) -> list[tuple[float, float, float]]:
    """Return (time_sec, center_x_px, smoothed_center_x_px) samples."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("opencv-python (cv2) is required for face tracking.") from exc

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

    raw_samples: list[tuple[float, float | None]] = []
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
                raw_samples.append((index / fps, float(x + w / 2.0)))
            else:
                raw_samples.append((index / fps, None))
        index += 1
    capture.release()

    if not raw_samples:
        return [(0.0, width / 2.0, width / 2.0)]

    first_detected = next((cx for _t, cx in raw_samples if cx is not None), width / 2.0)
    smoothed = first_detected
    samples: list[tuple[float, float, float]] = []
    # 12px deadband: tiny detector jitter is ignored, larger movements glide
    # via the EMA. Each call is one continuous cut segment, so the filter
    # resets cleanly at every cut boundary.
    deadband_px = 12.0
    for time_sec, raw_cx in raw_samples:
        target = raw_cx if raw_cx is not None else smoothed
        if abs(target - smoothed) > deadband_px:
            smoothed = ALPHA * target + (1.0 - ALPHA) * smoothed
        samples.append((time_sec, target, smoothed))
    return samples


def _try_rust_face_crop(payload: dict) -> str | None:
    try:
        from backend.app.services.rust_bridge import call_rust
    except ImportError:
        try:
            from app.services.rust_bridge import call_rust  # type: ignore[no-redef]
        except ImportError:
            return None
    res = call_rust("face_crop_expr", payload)
    if isinstance(res, dict) and isinstance(res.get("expression"), str):
        return res["expression"]
    return None


def build_crop_x_expression_from_samples(
    raw_samples: list[tuple[float, float | None]],
    source_width: int,
    source_height: int,
    *,
    center_fraction: float = 0.5,
    crop_left: int = 0,
    already_smoothed: bool = False,
) -> str:
    """Build an FFmpeg x-crop expression from (time_sec, face_cx_or_none) samples."""
    if not raw_samples:
        return "(iw-ow)/2"

    if not already_smoothed:
        rust_expr = _try_rust_face_crop(
            {
                "samples": [[float(t), (float(cx) if cx is not None else None)] for t, cx in raw_samples],
                "source_width": int(source_width),
                "source_height": int(source_height),
                "center_fraction": float(center_fraction),
                "crop_left": int(crop_left),
            }
        )
        if rust_expr is not None:
            return rust_expr

    crop_width = min(source_width, max(2, int(source_height * 9 / 16 / 2) * 2))
    first_detected = next((cx for _t, cx in raw_samples if cx is not None), source_width / 2.0)
    smoothed = float(first_detected)
    fraction = min(0.65, max(0.35, center_fraction))
    max_x = float(max(0, source_width - crop_width))
    left_offset = float(max(0, crop_left))

    points: list[tuple[float, float]] = []
    for time_sec, raw_cx in raw_samples:
        if already_smoothed:
            center_x = float(raw_cx) if raw_cx is not None else smoothed
            smoothed = center_x
        else:
            target = float(raw_cx) if raw_cx is not None else smoothed
            smoothed = ALPHA * target + (1.0 - ALPHA) * smoothed
            center_x = smoothed
        x = (center_x - left_offset) - crop_width * fraction
        x = max(0.0, min(max_x, x))
        points.append((time_sec, round(x, 1)))

    if len(points) > MAX_SAMPLES:
        step = len(points) / MAX_SAMPLES
        points = [points[int(i * step)] for i in range(MAX_SAMPLES)]

    if len(points) == 1:
        return f"{points[0][1]:.1f}"

    expr = f"{points[-1][1]:.1f}"
    for idx in range(len(points) - 2, -1, -1):
        curr_x = points[idx][1]
        next_time = points[idx + 1][0]
        expr = f"if(lt(t,{next_time:.3f}),{curr_x:.1f},{expr})"
    return expr


def crop_x_expression(
    video_path: str | Path,
    source_width: int,
    source_height: int,
    duration: float,
    center_fraction: float = 0.5,
    crop_left: int = 0,
) -> str:
    """Build an ffmpeg-compatible x expression for a 9:16 moving crop.

    Centers the crop window horizontally on the detected smoothed face X-center
    (accounting for any prior watermark left-crop) and clamps within frame bounds.
    """
    samples = track_face_centers(video_path)
    if not samples:
        return "(iw-ow)/2"
    smoothed_samples: list[tuple[float, float | None]] = [(t, smooth) for t, _raw, smooth in samples]
    return build_crop_x_expression_from_samples(
        smoothed_samples,
        source_width=source_width,
        source_height=source_height,
        center_fraction=center_fraction,
        crop_left=crop_left,
        already_smoothed=True,
    )
