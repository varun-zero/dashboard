"""OpenCV Haar face tracking & scene-framing analysis for smooth 9:16 crop paths.

Replaces choppy step-function crops with:
1. Multi-person wide-shot detection (`analyze_scene_framing`) so templates can
   automatically fall back to smooth wide-blur or dual-split framing instead of
   teleporting between guests.
2. Speaker-lock continuity + pan velocity clamping + stability deadband.
3. Continuous linear interpolation (`lerp`) FFmpeg expressions so camera motion
   glides smoothly at 30fps with zero step-jumps or micro-jitter.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Sequence

ALPHA = 0.14  # exponential smoothing factor
MAX_SAMPLES = 32
MAX_KEYFRAMES = 20
DEFAULT_DEADBAND_PX = 48.0
DEFAULT_MAX_PAN_PX_PER_SEC = 45.0


@dataclass(frozen=True)
class SceneFramingAnalysis:
    """Summary of face distribution across a video clip."""

    source_width: int
    source_height: int
    is_multi_person: bool
    multi_face_ratio: float
    cluster_centers: tuple[float, ...]
    primary_center_x: float
    samples: tuple[tuple[float, float, float], ...]


def classify_scene_faces(
    frame_detections: Sequence[tuple[float, Sequence[float]]],
    source_width: int,
    *,
    separation_ratio: float = 0.22,
) -> tuple[bool, float, tuple[float, ...], float]:
    """Pure multi-person scene classifier from per-frame face center X lists.

    Returns (is_multi_person, multi_face_ratio, cluster_centers, primary_center_x).
    """
    width = max(2.0, float(source_width))
    min_sep = width * separation_ratio

    frames_with_faces = 0
    multi_face_frames = 0
    all_xs: list[float] = []
    left_xs: list[float] = []
    right_xs: list[float] = []
    side_switches = 0
    last_side: str | None = None

    for _t, xs in frame_detections:
        valid = sorted(float(x) for x in xs if 0.0 <= float(x) <= width)
        if not valid:
            continue
        frames_with_faces += 1
        all_xs.extend(valid)

        # Count frames with at least two well-separated faces simultaneously
        if len(valid) >= 2 and (valid[-1] - valid[0]) >= min_sep:
            multi_face_frames += 1

        # Partition into left / right half clusters to catch alternating speaker wide shots
        for x in valid:
            if x <= width * 0.45:
                left_xs.append(x)
            elif x >= width * 0.55:
                right_xs.append(x)

        dom = valid[0] if len(valid) == 1 else (valid[0] + valid[-1]) / 2.0
        side = "L" if dom < width * 0.42 else ("R" if dom > width * 0.58 else "C")
        if side in ("L", "R"):
            if last_side in ("L", "R") and side != last_side:
                side_switches += 1
            last_side = side

    if frames_with_faces == 0:
        return False, 0.0, (width / 2.0,), width / 2.0

    multi_ratio = round(multi_face_frames / frames_with_faces, 3)
    has_two_clusters = (
        len(left_xs) >= max(2, frames_with_faces // 5)
        and len(right_xs) >= max(2, frames_with_faces // 5)
        and (median(right_xs) - median(left_xs)) >= min_sep
    )
    is_multi = multi_ratio >= 0.25 or (has_two_clusters and side_switches >= 2)

    clusters: list[float] = []
    if left_xs and right_xs and (median(right_xs) - median(left_xs)) >= min_sep:
        clusters = [round(float(median(left_xs)), 1), round(float(median(right_xs)), 1)]
    else:
        clusters = [round(float(median(all_xs)), 1)]

    primary_x = round(float(median(all_xs)), 1)
    return is_multi, multi_ratio, tuple(clusters), primary_x


def _smooth_single_speaker_track(
    raw_samples: Sequence[tuple[float, float | None]],
    source_width: float,
    *,
    deadband_px: float = DEFAULT_DEADBAND_PX,
    max_pan_px_per_sec: float = DEFAULT_MAX_PAN_PX_PER_SEC,
) -> list[tuple[float, float, float]]:
    """Apply deadband + velocity-clamped EMA smoothing with zero teleport jumps."""
    if not raw_samples:
        mid = source_width / 2.0
        return [(0.0, mid, mid)]

    first_detected = next((cx for _t, cx in raw_samples if cx is not None), source_width / 2.0)
    smoothed = float(first_detected)
    prev_t = float(raw_samples[0][0])
    out: list[tuple[float, float, float]] = []

    for idx, (time_sec, raw_cx) in enumerate(raw_samples):
        t = float(time_sec)
        target = float(raw_cx) if raw_cx is not None else smoothed
        dt = max(0.033, t - prev_t) if idx > 0 else 0.033

        diff = target - smoothed
        if abs(diff) > deadband_px:
            desired = smoothed + ALPHA * diff
            if max_pan_px_per_sec > 0:
                max_step = max_pan_px_per_sec * dt
                step = max(-max_step, min(max_step, desired - smoothed))
                smoothed = smoothed + step
            else:
                smoothed = desired

        out.append((round(t, 3), round(target, 1), round(smoothed, 1)))
        prev_t = t

    return out


def analyze_scene_framing(
    video_path: str | Path,
    max_samples: int = MAX_SAMPLES,
    *,
    deadband_px: float = DEFAULT_DEADBAND_PX,
    max_pan_px_per_sec: float = DEFAULT_MAX_PAN_PX_PER_SEC,
) -> SceneFramingAnalysis:
    """Detect faces across sampled frames and classify single-speaker vs multi-person wide shot."""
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
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)
    stride = max(1, int(frame_count / max_samples)) if frame_count else 1

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(str(cascade_path))

    frame_detections: list[tuple[float, list[float]]] = []
    raw_samples: list[tuple[float, float | None]] = []
    locked_x: float | None = None
    index = 0

    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index % stride == 0:
            t_sec = index / fps
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
            )
            centers = [float(x + w / 2.0) for (x, _y, w, _h) in faces]
            frame_detections.append((t_sec, centers))
            if len(faces):
                # Prefer face continuity with the locked speaker rather than jumping
                # to whichever background listener briefly leans forward.
                if locked_x is not None and len(faces) > 1:
                    chosen_x = min(centers, key=lambda cx: abs(cx - locked_x))
                else:
                    x, _y, w, _h = max(faces, key=lambda box: box[2] * box[3])
                    chosen_x = float(x + w / 2.0)
                locked_x = chosen_x
                raw_samples.append((t_sec, chosen_x))
            else:
                raw_samples.append((t_sec, None))
        index += 1
    capture.release()

    is_multi, multi_ratio, clusters, primary_x = classify_scene_faces(frame_detections, width)
    smoothed = _smooth_single_speaker_track(
        raw_samples,
        float(width),
        deadband_px=deadband_px,
        max_pan_px_per_sec=max_pan_px_per_sec,
    )
    return SceneFramingAnalysis(
        source_width=width,
        source_height=height,
        is_multi_person=is_multi,
        multi_face_ratio=multi_ratio,
        cluster_centers=clusters,
        primary_center_x=primary_x,
        samples=tuple(smoothed),
    )


def track_face_centers(video_path: str | Path, max_samples: int = MAX_SAMPLES) -> list[tuple[float, float, float]]:
    """Return (time_sec, center_x_px, smoothed_center_x_px) samples."""
    analysis = analyze_scene_framing(video_path, max_samples=max_samples)
    return list(analysis.samples)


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


def _compress_keyframes(
    points: list[tuple[float, float]],
    *,
    max_keyframes: int = MAX_KEYFRAMES,
    min_delta_px: float = 3.0,
) -> list[tuple[float, float]]:
    """Keep endpoints and meaningful inflection keyframes so FFmpeg expressions stay compact & smooth."""
    if len(points) <= 2:
        return points

    # Deduplicate timestamps (keep latest value for same timestamp)
    deduped: list[tuple[float, float]] = []
    for t, x in points:
        if deduped and abs(t - deduped[-1][0]) < 1e-3:
            deduped[-1] = (t, x)
        else:
            deduped.append((t, x))

    if len(deduped) <= 2:
        return deduped

    # Collapse long flat plateaus into start+end of plateau
    pruned: list[tuple[float, float]] = [deduped[0]]
    for idx in range(1, len(deduped) - 1):
        prev_x = pruned[-1][1]
        curr_t, curr_x = deduped[idx]
        next_x = deduped[idx + 1][1]
        if abs(curr_x - prev_x) < min_delta_px and abs(next_x - curr_x) < min_delta_px:
            continue
        pruned.append((curr_t, curr_x))
    pruned.append(deduped[-1])

    if len(pruned) > max_keyframes:
        step = (len(pruned) - 1) / float(max_keyframes - 1)
        pruned = [pruned[round(i * step)] for i in range(max_keyframes)]
    return pruned


def build_crop_x_expression_from_samples(
    raw_samples: list[tuple[float, float | None]],
    source_width: int,
    source_height: int,
    *,
    center_fraction: float = 0.5,
    crop_left: int = 0,
    already_smoothed: bool = False,
    deadband_px: float = DEFAULT_DEADBAND_PX,
    max_pan_px_per_sec: float = DEFAULT_MAX_PAN_PX_PER_SEC,
    smooth_lerp: bool = True,
) -> str:
    """Build a smooth continuous linear-interpolated FFmpeg x-crop expression.

    Eliminates staircase teleporting by:
    - Locking to a single constant median X if total horizontal drift <= deadband_px.
    - Clamping pan speed to <= max_pan_px_per_sec.
    - Emitting continuous linear interpolation `x0 + dx*(t-t0)/dt` between keyframes
      instead of discontinuous step jumps.
    """
    if not raw_samples:
        return "(iw-ow)/2"

    if not already_smoothed and not smooth_lerp:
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
    prev_t = float(raw_samples[0][0])
    for idx, (time_sec, raw_cx) in enumerate(raw_samples):
        t = float(time_sec)
        if already_smoothed:
            center_x = float(raw_cx) if raw_cx is not None else smoothed
            smoothed = center_x
        else:
            target = float(raw_cx) if raw_cx is not None else smoothed
            dt = max(0.033, t - prev_t) if idx > 0 else 0.033
            if abs(target - smoothed) > deadband_px:
                desired = ALPHA * target + (1.0 - ALPHA) * smoothed
                if max_pan_px_per_sec > 0:
                    max_step = max_pan_px_per_sec * dt
                    smoothed += max(-max_step, min(max_step, desired - smoothed))
                else:
                    smoothed = desired
            center_x = smoothed
        prev_t = t
        x = (center_x - left_offset) - crop_width * fraction
        x = max(0.0, min(max_x, x))
        points.append((round(t, 3), round(x, 1)))

    # Velocity-clamp output crop coordinates as a final safety guarantee against sudden jumps.
    if max_pan_px_per_sec > 0 and len(points) > 1:
        clamped: list[tuple[float, float]] = [points[0]]
        for t, x in points[1:]:
            pt, px = clamped[-1]
            dt = max(0.033, t - pt)
            max_step = max_pan_px_per_sec * dt
            nx = px + max(-max_step, min(max_step, x - px))
            clamped.append((t, round(max(0.0, min(max_x, nx)), 1)))
        points = clamped

    xs = [p[1] for p in points]
    # Steady-shot lock: if total drift across the clip is within the deadband, lock rock-solid.
    if len(points) == 1 or (max(xs) - min(xs)) <= max(8.0, deadband_px * 0.5):
        locked = round(float(median(xs)), 1)
        return f"{locked:.1f}"

    points = _compress_keyframes(points, max_keyframes=MAX_KEYFRAMES)
    if len(points) == 1:
        return f"{points[0][1]:.1f}"

    if not smooth_lerp:
        expr = f"{points[-1][1]:.1f}"
        for idx in range(len(points) - 2, -1, -1):
            curr_x = points[idx][1]
            next_time = points[idx + 1][0]
            expr = f"if(lt(t,{next_time:.3f}),{curr_x:.1f},{expr})"
        return expr

    # Continuous piecewise linear interpolation (lerp) across keyframes:
    # For t in [t0, t1): x(t) = x0 + (x1 - x0) * (t - t0) / (t1 - t0)
    expr = f"{points[-1][1]:.1f}"
    for idx in range(len(points) - 2, -1, -1):
        t0, x0 = points[idx]
        t1, x1 = points[idx + 1]
        dt = max(0.001, t1 - t0)
        dx = round(x1 - x0, 1)
        if abs(dx) < 0.2:
            seg_expr = f"{x0:.1f}"
        else:
            seg_expr = f"({x0:.1f}+({dx:+.1f})*(t-{t0:.3f})/{dt:.3f})"
        expr = f"if(lt(t,{t1:.3f}),{seg_expr},{expr})"

    if points[0][0] > 0.001:
        expr = f"if(lt(t,{points[0][0]:.3f}),{points[0][1]:.1f},{expr})"
    return expr


def crop_x_expression(
    video_path: str | Path,
    source_width: int,
    source_height: int,
    duration: float,
    center_fraction: float = 0.5,
    crop_left: int = 0,
    *,
    deadband_px: float = DEFAULT_DEADBAND_PX,
    max_pan_px_per_sec: float = DEFAULT_MAX_PAN_PX_PER_SEC,
) -> str:
    """Build a smooth ffmpeg-compatible x expression for a 9:16 moving crop.

    Centers the crop window horizontally on the detected smoothed face X-center
    (accounting for any prior watermark left-crop), clamps pan speed, and
    linearly interpolates between keyframes so there are zero step jumps.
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
        deadband_px=deadband_px,
        max_pan_px_per_sec=max_pan_px_per_sec,
        smooth_lerp=True,
    )
