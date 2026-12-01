"""Predefined Reels/Shorts templates and deterministic smoothness rules.

Every template enforces strict framing, temporal pacing, motion clamping, and
broadcast-safe 1080x1920 typography rules so exports never suffer from
frame-skipping micro-cuts, teleporting face-crops, duplicate split-screen
panels, or off-center unstyled captions.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Sequence

from editor.pipeline.spec_schema import CutSegment, EditSpec, LayoutMode

TemplateId = Literal[
    "podcast_wide_blur",
    "podcast_speaker_lock",
    "podcast_split_dual",
    "tech_explainer_clean",
    "cinematic_locked_center",
]

# Synchronized 1080x1920 mobile safe zone (mirrors contact_sheet.py, remotion, pulsecut_project)
SAFE_ZONE_TOP = 288
SAFE_ZONE_BOTTOM = 672
SAFE_ZONE_LEFT = 48
SAFE_ZONE_RIGHT = 192
CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920


@dataclass(frozen=True)
class MotionRule:
    """Deterministic temporal pacing and camera-motion bounds."""

    fps: int = 30
    camera_motion: Literal["locked", "smooth_lerp"] = "locked"
    max_pan_px_per_sec: float = 0.0
    deadband_px: float = 48.0
    max_zoom: float = 1.0
    min_segment_sec: float = 2.5
    min_cut_gap_sec: float = 0.55
    min_zoom_segment_sec: float = 3.0
    pause_threshold_sec: float = 0.75


@dataclass(frozen=True)
class CaptionStyleRule:
    """Broadcast-safe ASS / typography configuration inside 1080x1920 safe bounds."""

    font_name: str = "Inter"
    font_size: int = 68
    uppercase: bool = False
    primary_hex: str = "#FFFFFF"
    accent_hex: str = "#F59E0B"
    outline_hex: str = "#000000"
    pill_bg_hex: str = "#0F172A"
    # BorderStyle 1 = crisp stroke + drop shadow; 3 = opaque padded pill box
    border_style: int = 1
    outline_px: int = 6
    shadow_px: int = 3
    # Symmetric horizontal margins (>= max(SAFE_LEFT=48, SAFE_RIGHT=192)) keep
    # Alignment=2 mathematically centered at x=540 while respecting the right rail.
    margin_l: int = 192
    margin_r: int = 192
    margin_v: int = 690
    active_scale_pct: int = 106
    hook_font_size: int = 52
    hook_margin_v: int = 310
    hook_bg_hex: str = "#0F172A"
    hook_outline_px: int = 14


@dataclass(frozen=True)
class TemplateSpec:
    """Complete predefined Short/Reel editing rulebook."""

    id: TemplateId
    name: str
    description: str
    recommended_for: str
    layout_mode: LayoutMode
    default_theme: str
    multi_person_fallback: TemplateId | None
    blur_sigma: int
    bg_darken: float
    # Y-top placement for 16:9 blurred_backdrop foreground so hook (310..440)
    # and captions (1110..1230) never collide with faces.
    fg_y_top: int
    motion: MotionRule
    captions: CaptionStyleRule

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


TEMPLATES: dict[TemplateId, TemplateSpec] = {
    "podcast_wide_blur": TemplateSpec(
        id="podcast_wide_blur",
        name="Podcast Wide + Blur Fill",
        description=(
            "Locks the full 16:9 studio frame sharp in the center band over a dark Gaussian-blurred "
            "9:16 fill. Zero cropping, zero camera jumping, and collision-free zones for hook + captions."
        ),
        recommended_for="Multi-person podcasts, group interviews, wide studio shots (2-4 guests)",
        layout_mode="blurred_backdrop",
        default_theme="podcasts-streamers",
        multi_person_fallback=None,
        blur_sigma=28,
        bg_darken=-0.14,
        fg_y_top=468,
        motion=MotionRule(
            fps=30,
            camera_motion="locked",
            max_pan_px_per_sec=0.0,
            deadband_px=64.0,
            max_zoom=1.0,
            min_segment_sec=2.5,
            min_cut_gap_sec=0.55,
            min_zoom_segment_sec=3.2,
            pause_threshold_sec=0.75,
        ),
        captions=CaptionStyleRule(
            font_name="Inter",
            font_size=70,
            uppercase=False,
            primary_hex="#FFFFFF",
            accent_hex="#F59E0B",
            outline_hex="#000000",
            pill_bg_hex="#0F172A",
            border_style=1,
            outline_px=6,
            shadow_px=3,
            margin_l=192,
            margin_r=192,
            margin_v=690,
            active_scale_pct=106,
            hook_font_size=50,
            hook_margin_v=308,
            hook_bg_hex="#0F172A",
            hook_outline_px=14,
        ),
    ),
    "podcast_speaker_lock": TemplateSpec(
        id="podcast_speaker_lock",
        name="Podcast Single-Speaker Smooth Lock",
        description=(
            "Smooth continuous linear-interpolated speaker framing capped at 45 px/s with a 48px "
            "stability deadband. Automatically falls back to Podcast Wide + Blur Fill if 2+ people "
            "share a wide shot so the camera never teleports between faces."
        ),
        recommended_for="Solo podcasts, close-up monologues, CastCutsFM default",
        layout_mode="face_track",
        default_theme="podcasts-streamers",
        multi_person_fallback="podcast_wide_blur",
        blur_sigma=28,
        bg_darken=-0.14,
        fg_y_top=468,
        motion=MotionRule(
            fps=30,
            camera_motion="smooth_lerp",
            max_pan_px_per_sec=45.0,
            deadband_px=48.0,
            max_zoom=1.04,
            min_segment_sec=2.4,
            min_cut_gap_sec=0.55,
            min_zoom_segment_sec=3.0,
            pause_threshold_sec=0.70,
        ),
        captions=CaptionStyleRule(
            font_name="Inter",
            font_size=68,
            uppercase=False,
            primary_hex="#FFFFFF",
            accent_hex="#F59E0B",
            outline_hex="#000000",
            pill_bg_hex="#0F172A",
            border_style=1,
            outline_px=6,
            shadow_px=3,
            margin_l=192,
            margin_r=192,
            margin_v=690,
            active_scale_pct=106,
            hook_font_size=50,
            hook_margin_v=308,
            hook_bg_hex="#0F172A",
            hook_outline_px=14,
        ),
    ),
    "podcast_split_dual": TemplateSpec(
        id="podcast_split_dual",
        name="Podcast Dual-Speaker Split",
        description=(
            "True Host-Left (top 1080x958) and Guest-Right (bottom 1080x958) split-screen with a "
            "4px slate divider. Frames distinct left/right halves (or two camera files) and never "
            "duplicates the same wide shot twice."
        ),
        recommended_for="Two-person podcast debates, host vs. guest side-by-side table shots",
        layout_mode="split_screen",
        default_theme="podcasts-streamers",
        multi_person_fallback=None,
        blur_sigma=24,
        bg_darken=-0.12,
        fg_y_top=468,
        motion=MotionRule(
            fps=30,
            camera_motion="locked",
            max_pan_px_per_sec=0.0,
            deadband_px=64.0,
            max_zoom=1.0,
            min_segment_sec=2.5,
            min_cut_gap_sec=0.55,
            min_zoom_segment_sec=3.2,
            pause_threshold_sec=0.75,
        ),
        captions=CaptionStyleRule(
            font_name="Inter",
            font_size=64,
            uppercase=False,
            primary_hex="#FFFFFF",
            accent_hex="#F59E0B",
            outline_hex="#000000",
            pill_bg_hex="#0F172A",
            border_style=3,
            outline_px=14,
            shadow_px=0,
            margin_l=192,
            margin_r=192,
            margin_v=696,
            active_scale_pct=105,
            hook_font_size=48,
            hook_margin_v=308,
            hook_bg_hex="#0F172A",
            hook_outline_px=14,
        ),
    ),
    "tech_explainer_clean": TemplateSpec(
        id="tech_explainer_clean",
        name="Tech & AI Clean Explainer",
        description=(
            "Crisp uncropped blurred-backdrop framing that keeps benchmarks, code, and slides "
            "razor-sharp with zero camera drift and high-contrast cyan active-word pills."
        ),
        recommended_for="ByteCutsFM default, AI demos, product breakdowns, screen recordings",
        layout_mode="blurred_backdrop",
        default_theme="tech-ai",
        multi_person_fallback=None,
        blur_sigma=30,
        bg_darken=-0.18,
        fg_y_top=468,
        motion=MotionRule(
            fps=30,
            camera_motion="locked",
            max_pan_px_per_sec=0.0,
            deadband_px=64.0,
            max_zoom=1.0,
            min_segment_sec=2.5,
            min_cut_gap_sec=0.55,
            min_zoom_segment_sec=3.2,
            pause_threshold_sec=0.75,
        ),
        captions=CaptionStyleRule(
            font_name="Inter",
            font_size=64,
            uppercase=False,
            primary_hex="#FFFFFF",
            accent_hex="#22D3EE",
            outline_hex="#000000",
            pill_bg_hex="#0F172A",
            border_style=3,
            outline_px=12,
            shadow_px=0,
            margin_l=192,
            margin_r=192,
            margin_v=690,
            active_scale_pct=105,
            hook_font_size=48,
            hook_margin_v=308,
            hook_bg_hex="#0F172A",
            hook_outline_px=14,
        ),
    ),
    "cinematic_locked_center": TemplateSpec(
        id="cinematic_locked_center",
        name="Cinematic Locked Center 9:16",
        description=(
            "Full-bleed vertical locked-center crop with zero camera swimming and gentle punch-in "
            "only on sustained segments (>= 3.2s). Bold uppercase impact captions."
        ),
        recommended_for="Vertical-native 9:16 clips, centered solo speakers, high-energy hooks",
        layout_mode="full_vertical",
        default_theme="podcasts-streamers",
        multi_person_fallback=None,
        blur_sigma=24,
        bg_darken=-0.10,
        fg_y_top=468,
        motion=MotionRule(
            fps=30,
            camera_motion="locked",
            max_pan_px_per_sec=0.0,
            deadband_px=64.0,
            max_zoom=1.05,
            min_segment_sec=2.8,
            min_cut_gap_sec=0.60,
            min_zoom_segment_sec=3.2,
            pause_threshold_sec=0.80,
        ),
        captions=CaptionStyleRule(
            font_name="Inter",
            font_size=72,
            uppercase=True,
            primary_hex="#FFFFFF",
            accent_hex="#F59E0B",
            outline_hex="#000000",
            pill_bg_hex="#0F172A",
            border_style=1,
            outline_px=7,
            shadow_px=3,
            margin_l=192,
            margin_r=192,
            margin_v=690,
            active_scale_pct=107,
            hook_font_size=50,
            hook_margin_v=308,
            hook_bg_hex="#0F172A",
            hook_outline_px=14,
        ),
    ),
}

TEMPLATE_IDS: tuple[TemplateId, ...] = tuple(TEMPLATES.keys())


def list_templates() -> list[dict[str, Any]]:
    """Return JSON-serializable metadata for every predefined Reels/Shorts template."""
    return [tpl.to_dict() for tpl in TEMPLATES.values()]


def default_template_for_channel(channel_slug: str | None) -> TemplateId:
    """Choose the default smooth template for a channel slug."""
    slug = (channel_slug or "").strip().lower()
    if slug == "bytecutsfm":
        return "tech_explainer_clean"
    if slug == "castcutsfm":
        return "podcast_speaker_lock"
    return "podcast_wide_blur"


def resolve_template(
    template_id: str | None = None,
    *,
    channel_slug: str | None = None,
    layout_mode: str | None = None,
) -> TemplateSpec:
    """Resolve an explicit template ID, or infer the best matching predefined template."""
    if template_id:
        key = str(template_id).strip().lower()
        if key not in TEMPLATES:
            raise ValueError(
                f"Unknown template '{template_id}'. Valid templates: {', '.join(TEMPLATE_IDS)}"
            )
        return TEMPLATES[key]  # type: ignore[index]

    slug = (channel_slug or "").strip().lower()
    if layout_mode == "split_screen":
        return TEMPLATES["podcast_split_dual"]
    if layout_mode == "full_vertical":
        return TEMPLATES["cinematic_locked_center"]
    if layout_mode == "face_track":
        return TEMPLATES["podcast_speaker_lock"]
    if layout_mode == "blurred_backdrop":
        if slug == "bytecutsfm":
            return TEMPLATES["tech_explainer_clean"]
        return TEMPLATES["podcast_wide_blur"]

    return TEMPLATES[default_template_for_channel(slug)]


def enforce_smooth_cuts(
    cuts: Sequence[CutSegment],
    template: TemplateSpec,
    *,
    source_duration: float | None = None,
) -> list[CutSegment]:
    """Normalize cut segments to eliminate micro-cut stuttering and erratic zoom pops.

    Rules enforced:
    1. Sort segments chronologically and clamp within [0, source_duration].
    2. Bridge tiny gaps (< template.motion.min_cut_gap_sec) continuously so speech
       never chops mid-breath.
    3. Merge sub-minimum fragments (< template.motion.min_segment_sec) into adjacent
       segments instead of emitting jittery 0.5s jump-cut flashes.
    4. Clamp zoom strictly to [1.0, template.motion.max_zoom] and disable punch-in
       zoom on segments shorter than template.motion.min_zoom_segment_sec.
    """
    if not cuts:
        return []

    motion = template.motion
    cleaned: list[tuple[float, float, float]] = []
    for seg in cuts:
        start = max(0.0, float(seg.start_sec))
        end = float(seg.end_sec)
        if source_duration is not None and source_duration > 0:
            end = min(end, float(source_duration))
        if end - start >= 0.2:
            cleaned.append((start, end, float(seg.zoom or 1.0)))

    if not cleaned:
        return []

    cleaned.sort(key=lambda item: (item[0], item[1]))

    # Pass 1: bridge tiny gaps and merge overlapping segments so audio/video stays fluid.
    bridged: list[list[float]] = []
    for start, end, zoom in cleaned:
        if not bridged:
            bridged.append([start, end, zoom])
            continue
        prev = bridged[-1]
        gap = start - prev[1]
        if gap < motion.min_cut_gap_sec:
            prev[1] = max(prev[1], end)
            # Keep smoother/lower zoom when bridging to prevent sudden jumps
            prev[2] = min(prev[2], zoom)
        else:
            bridged.append([start, end, zoom])

    # Pass 2: eliminate short stuttery islands (< min_segment_sec) by merging into
    # the nearest neighbor when reasonably close, preventing rapid 0.5-1.5s flashes.
    merged: list[list[float]] = []
    for seg in bridged:
        dur = seg[1] - seg[0]
        if merged and dur < motion.min_segment_sec:
            gap = seg[0] - merged[-1][1]
            if gap <= 1.5:
                merged[-1][1] = max(merged[-1][1], seg[1])
                continue
        merged.append(seg)

    # If the very first segment is still a tiny flash and a second segment follows closely, merge forward.
    if len(merged) >= 2 and (merged[0][1] - merged[0][0]) < motion.min_segment_sec:
        if (merged[1][0] - merged[0][1]) <= 1.5:
            merged[1][0] = merged[0][0]
            merged.pop(0)

    # Pass 3: enforce template zoom bounds cleanly.
    result: list[CutSegment] = []
    for start, end, raw_zoom in merged:
        dur = end - start
        if motion.max_zoom <= 1.001 or dur < motion.min_zoom_segment_sec:
            zoom = 1.0
        else:
            zoom = round(max(1.0, min(motion.max_zoom, raw_zoom)), 2)
        result.append(
            CutSegment(
                start_sec=round(start, 3),
                end_sec=round(end, 3),
                zoom=zoom,
            )
        )
    return result


def apply_template_rules(
    spec: EditSpec,
    template_id: str | None = None,
    *,
    explicit_layout: bool = False,
    explicit_theme: bool = False,
    source_duration: float | None = None,
) -> tuple[EditSpec, TemplateSpec]:
    """Return a copy of EditSpec normalized against a predefined template's rules."""
    tpl = resolve_template(
        template_id or spec.template,
        channel_slug=spec.channel_slug,
        layout_mode=spec.layout_mode if (explicit_layout and not (template_id or spec.template)) else None,
    )
    updated = spec.model_copy(deep=True)
    updated.template = tpl.id
    updated.fps = tpl.motion.fps
    if not explicit_layout:
        updated.layout_mode = tpl.layout_mode
    if not explicit_theme and (not updated.theme or updated.theme == "tech-ai" and tpl.default_theme != "tech-ai"):
        updated.theme = tpl.default_theme
    if updated.cuts:
        updated.cuts = enforce_smooth_cuts(updated.cuts, tpl, source_duration=source_duration)
    return updated, tpl


def hex_to_ass_bgr(hex_color: str, alpha: int = 0) -> str:
    """Convert '#RRGGBB' + alpha (0=opaque..255=transparent) to ASS '&HAABBGGRR'."""
    cleaned = (hex_color or "#FFFFFF").strip().lstrip("#")
    if len(cleaned) != 6:
        cleaned = "FFFFFF"
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    a = max(0, min(255, int(alpha)))
    return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"
