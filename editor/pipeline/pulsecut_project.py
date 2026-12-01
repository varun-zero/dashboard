"""Pure project-model helpers for the PulseCut engine adapter.

No I/O, no binary dependency: shared by the JSON-RPC agent shim, the render
adapter, tests, and the remix-hook path.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from editor.pipeline.caption_chunker import chunk_captions
from editor.pipeline.spec_schema import EditSpec

SAFE_ZONE = {"top": 288, "bottom": 672, "left": 48, "right": 192}
CANVAS = {"width": 1080, "height": 1920, "fps": 30}
ACCENT = "#F59E0B"
PILL_BG = "rgba(15, 23, 42, 0.85)"


def clamp_box(x: float, y: float, width: float, height: float) -> dict[str, float]:
    """Clamp a text box strictly inside the synchronized mobile safe zone."""
    safe_w = CANVAS["width"] - SAFE_ZONE["left"] - SAFE_ZONE["right"]
    safe_h = CANVAS["height"] - SAFE_ZONE["top"] - SAFE_ZONE["bottom"]
    width = min(max(1.0, float(width)), safe_w)
    height = min(max(1.0, float(height)), safe_h)
    max_x = SAFE_ZONE["left"] + safe_w - width
    max_y = SAFE_ZONE["top"] + safe_h - height
    return {
        "x": float(min(max(SAFE_ZONE["left"], x), max_x)),
        "y": float(min(max(SAFE_ZONE["top"], y), max_y)),
        "width": float(width),
        "height": float(height),
    }


def build_project(spec: EditSpec, output_mp4: str | Path) -> dict[str, Any]:
    """Translate an EditSpec into a multi-track .pulsecut timeline document."""
    from editor.pipeline.templates import resolve_template

    tpl = resolve_template(
        spec.template,
        channel_slug=spec.channel_slug,
        layout_mode=spec.layout_mode,
    )
    accent = tpl.captions.accent_hex
    hook = spec.hook
    # Symmetric horizontal centering within the 1080px canvas while staying inside [48, 888]
    hook_box = clamp_box(192, tpl.captions.hook_margin_v, 696, 150)

    caption_nodes: list[dict[str, Any]] = []
    for chunk in chunk_captions(spec.captions):
        box = clamp_box(192, 1080, 696, 168)
        caption_nodes.append({
            "id": f"cap-{len(caption_nodes):02d}",
            "type": "caption_chunk",
            "text": chunk["text"],
            "start": chunk["start"],
            "end": chunk["end"],
            "box": box,
            "background": PILL_BG,
            "word_gap_px": 10,
            "words": [
                {
                    "text": word["word"],
                    "start": word["start"],
                    "end": word["end"],
                    "active_color": accent,
                    "idle_color": "#FFFFFF",
                }
                for word in chunk["words"]
            ],
        })

    sfx_nodes: list[dict[str, Any]] = []
    sfx_root = Path(__file__).resolve().parents[1] / "assets" / "sfx"
    for cue in spec.audio_mix.sfx_cues:
        candidate = sfx_root / cue.id
        if candidate.is_file():
            sfx_nodes.append({
                "id": cue.id,
                "at_sec": cue.at_sec,
                "volume": cue.volume,
                "in_gap": cue.in_gap,
                "path": str(candidate),
            })

    music_node = None
    if spec.audio_mix.music_bed:
        music_path = sfx_root / spec.audio_mix.music_bed
        if music_path.is_file():
            music_node = {
                "path": str(music_path),
                "volume": spec.audio_mix.music_volume,
            }

    return {
        "version": 1,
        "template": tpl.id,
        "canvas": CANVAS,
        "safe_zone": SAFE_ZONE,
        "output": str(output_mp4),
        "show_safe_zone": bool(spec.show_safe_zone),
        "channels": [
            {"id": "V1", "kind": "video", "source": spec.prepared_video_path or spec.source_video_path,
             "cuts": [c.model_dump() for c in spec.cuts]},
            {"id": "V2", "kind": "reframe", "mode": spec.layout_mode,
             "camera_motion": tpl.motion.camera_motion,
             "face_center": "speaker-face-x-center-clamped", "right_rail_px": SAFE_ZONE["right"]},
            {"id": "V3", "kind": "typography", "nodes": [
                {"id": "hook-card", "type": "hook", "headline": hook.headline,
                 "subtext": hook.subtext, "duration_sec": hook.duration_sec,
                 "box": hook_box, "background": PILL_BG, "accent": accent},
                *caption_nodes,
            ]},
            {"id": "A1", "kind": "audio", "path": spec.prepared_audio_path,
             "lufs": spec.audio.normalize_lufs},
            {"id": "A2", "kind": "music", "node": music_node},
            {"id": "A3", "kind": "sfx", "nodes": sfx_nodes},
        ],
    }


def mutate_hook(project: dict[str, Any], headline: str, subtext: str, duration_sec: float) -> dict[str, Any]:
    """Fast A/B hook swap: touch only the V3 hook node."""
    updated = dict(project)
    channels = [dict(ch) for ch in project.get("channels", [])]
    for channel in channels:
        if channel.get("id") == "V3":
            nodes = []
            for node in channel.get("nodes", []):
                if node.get("type") == "hook":
                    node = dict(node)
                    node["headline"] = headline
                    node["subtext"] = subtext
                    node["duration_sec"] = duration_sec
                nodes.append(node)
            channel["nodes"] = nodes
    updated["channels"] = channels
    return updated


def shift_timeline(project: dict[str, Any], delta: float) -> dict[str, Any]:
    """Spoken-hook splice support: ripple-shift body captions and SFX markers."""
    updated = dict(project)
    channels = [dict(ch) for ch in project.get("channels", [])]
    for channel in channels:
        if channel.get("id") == "V3":
            nodes = []
            for node in channel.get("nodes", []):
                if node.get("type") == "hook":
                    nodes.append(node)
                    continue
                node = dict(node)
                node["start"] = round(float(node.get("start", 0)) + delta, 3)
                node["end"] = round(float(node.get("end", 0)) + delta, 3)
                words = []
                for word in node.get("words", []):
                    word = dict(word)
                    word["start"] = round(float(word.get("start", 0)) + delta, 3)
                    word["end"] = round(float(word.get("end", 0)) + delta, 3)
                    words.append(word)
                node["words"] = words
                nodes.append(node)
            channel["nodes"] = nodes
        elif channel.get("id") == "A3":
            nodes = []
            for node in channel.get("nodes", []):
                node = dict(node)
                node["at_sec"] = round(float(node.get("at_sec", 0)) + delta, 3)
                nodes.append(node)
            channel["nodes"] = nodes
    updated["channels"] = channels
    return updated
