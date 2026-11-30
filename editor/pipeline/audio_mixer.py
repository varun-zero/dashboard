"""Custom SFX pack registry, strict path confinement, guardrails, and FFmpeg mix math."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from editor.pipeline.spec_schema import AudioMixConfig, EditSpec, SfxCue

ROOT_DIR = Path(__file__).resolve().parents[2]
SFX_ROOT = ROOT_DIR / "editor" / "assets" / "sfx"

MUSIC_VOL_MIN = 0.05
MUSIC_VOL_MAX = 0.10
MUSIC_VOL_DEFAULT = 0.08

SPEECH_SFX_VOL_MIN = 0.15
SPEECH_SFX_VOL_MAX = 0.35
SPEECH_SFX_VOL_DEFAULT = 0.25

GAP_SFX_VOL_MIN = 0.40
GAP_SFX_VOL_MAX = 0.60
GAP_SFX_VOL_DEFAULT = 0.45

INTRO_GUARD_SEC = 1.0
OUTRO_GUARD_SEC = 1.5
BYTECUTSFM_MIN_SFX_GAP_SEC = 3.0
MAX_SFX_PER_45S = 8


@dataclass
class AudioMixIssue:
    code: str
    severity: str  # "warning" | "error"
    message: str


@dataclass
class AudioMixValidation:
    warnings: list[AudioMixIssue] = field(default_factory=list)
    errors: list[AudioMixIssue] = field(default_factory=list)
    resolved_music_bed: Path | None = None
    resolved_cues: list[tuple[SfxCue, Path, float]] = field(default_factory=list)


def clamp_music_volume(volume: float | None) -> float:
    if volume is None:
        return MUSIC_VOL_DEFAULT
    return round(max(MUSIC_VOL_MIN, min(MUSIC_VOL_MAX, float(volume))), 3)


def clamp_sfx_volume(volume: float | None, *, in_gap: bool = False) -> float:
    if in_gap:
        base = GAP_SFX_VOL_DEFAULT if volume is None else float(volume)
        return round(max(GAP_SFX_VOL_MIN, min(GAP_SFX_VOL_MAX, base)), 3)
    base = SPEECH_SFX_VOL_DEFAULT if volume is None else float(volume)
    return round(max(SPEECH_SFX_VOL_MIN, min(SPEECH_SFX_VOL_MAX, base)), 3)


def load_sfx_manifest(sfx_root: Path = SFX_ROOT) -> dict[str, dict]:
    manifest_path = Path(sfx_root) / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    entries = raw.get("assets", raw) if isinstance(raw, dict) else {}
    if isinstance(entries, list):
        return {
            str(item["id"]): item
            for item in entries
            if isinstance(item, dict) and item.get("id") and item.get("path")
        }
    if isinstance(entries, dict):
        return {str(k): v for k, v in entries.items() if isinstance(v, dict)}
    return {}


def resolve_confined_sfx_path(
    ref: str,
    *,
    sfx_root: Path = SFX_ROOT,
    manifest: dict[str, dict] | None = None,
) -> Path:
    """Resolve an SFX ID or relative path strictly inside editor/assets/sfx/.

    Blocks directory traversal (`..`), absolute paths outside sfx_root, and symlink escapes.
    """
    raw_ref = (ref or "").strip()
    if not raw_ref:
        raise ValueError("SFX reference cannot be empty.")

    root_resolved = Path(sfx_root).resolve()
    table = manifest if manifest is not None else load_sfx_manifest(root_resolved)
    rel_path = raw_ref
    if raw_ref in table and isinstance(table[raw_ref], dict) and table[raw_ref].get("path"):
        rel_path = str(table[raw_ref]["path"]).strip()

    candidate_input = Path(rel_path)
    if candidate_input.is_absolute():
        raise ValueError(f"Absolute SFX path rejected: '{raw_ref}' must stay inside editor/assets/sfx/.")
    if ".." in candidate_input.parts:
        raise ValueError(f"Path traversal rejected in SFX reference: '{raw_ref}'.")

    resolved = (root_resolved / candidate_input).resolve()
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"SFX path escapes editor/assets/sfx/: '{raw_ref}'.")
    return resolved


def validate_audio_mix(
    spec: EditSpec,
    *,
    sfx_root: Path = SFX_ROOT,
) -> AudioMixValidation:
    """Validate audio_mix guardrails, resolve confined assets, and clamp volumes."""
    mix: AudioMixConfig = spec.audio_mix
    report = AudioMixValidation()
    manifest = load_sfx_manifest(sfx_root)
    duration = float(spec.duration_sec or 0.0)
    is_byte = (spec.channel_slug or "").strip().lower() == "bytecutsfm"

    # 1. Music bed resolution (optional)
    if mix.music_bed:
        try:
            bed_path = resolve_confined_sfx_path(mix.music_bed, sfx_root=sfx_root, manifest=manifest)
            if bed_path.is_file():
                report.resolved_music_bed = bed_path
            else:
                report.warnings.append(
                    AudioMixIssue(
                        code="SFX_MISSING_FILE",
                        severity="warning",
                        message=f"Music bed '{mix.music_bed}' not found on disk ({bed_path.name}); skipping cleanly.",
                    )
                )
        except ValueError as exc:
            report.errors.append(
                AudioMixIssue(code="SFX_PATH_ESCAPE", severity="error", message=str(exc))
            )

    # 2. SFX spam guardrails
    cues_sorted = sorted(mix.sfx_cues, key=lambda c: float(c.at_sec))
    max_total = MAX_SFX_PER_45S if duration <= 45.0 else int((duration / 45.0) * MAX_SFX_PER_45S)
    if len(cues_sorted) > max_total:
        report.warnings.append(
            AudioMixIssue(
                code="SFX_SPAM_TOTAL",
                severity="warning",
                message=(
                    f"Too many SFX cues ({len(cues_sorted)} > {max_total} max for "
                    f"{duration or 45.0:.0f}s Short). Keep hard cuts as the default."
                ),
            )
        )

    if is_byte and len(cues_sorted) >= 2:
        for prev, curr in zip(cues_sorted, cues_sorted[1:]):
            if float(curr.at_sec) - float(prev.at_sec) < BYTECUTSFM_MIN_SFX_GAP_SEC:
                report.warnings.append(
                    AudioMixIssue(
                        code="SFX_SPAM_BYTECUTSFM",
                        severity="warning",
                        message=(
                            f"bytecutsfm SFX cues at {prev.at_sec:.2f}s and {curr.at_sec:.2f}s are "
                            f"< {BYTECUTSFM_MIN_SFX_GAP_SEC:.0f}s apart (max 1 per 3s on bytecutsfm)."
                        ),
                    )
                )

    # 3. Per-cue window checks + path confinement + volume clamping
    for cue in cues_sorted:
        if float(cue.at_sec) < INTRO_GUARD_SEC and not mix.allow_intro_sfx:
            report.warnings.append(
                AudioMixIssue(
                    code="SFX_INTRO_WINDOW",
                    severity="warning",
                    message=(
                        f"SFX '{cue.id}' at {cue.at_sec:.2f}s is inside the first 1.0s "
                        "(set audio_mix.allow_intro_sfx=true to override)."
                    ),
                )
            )
        if duration > OUTRO_GUARD_SEC and float(cue.at_sec) > (duration - OUTRO_GUARD_SEC):
            report.warnings.append(
                AudioMixIssue(
                    code="SFX_OUTRO_WINDOW",
                    severity="warning",
                    message=(
                        f"SFX '{cue.id}' at {cue.at_sec:.2f}s falls within the final "
                        f"{OUTRO_GUARD_SEC:.1f}s of the Short."
                    ),
                )
            )

        try:
            resolved = resolve_confined_sfx_path(cue.id, sfx_root=sfx_root, manifest=manifest)
        except ValueError as exc:
            report.errors.append(
                AudioMixIssue(code="SFX_PATH_ESCAPE", severity="error", message=str(exc))
            )
            continue

        if not resolved.is_file():
            report.warnings.append(
                AudioMixIssue(
                    code="SFX_MISSING_FILE",
                    severity="warning",
                    message=f"SFX asset '{cue.id}' not found on disk; skipping cue at {cue.at_sec:.2f}s.",
                )
            )
            continue

        clamped_vol = clamp_sfx_volume(cue.volume, in_gap=cue.in_gap)
        report.resolved_cues.append((cue, resolved, clamped_vol))

    return report


def build_audio_mix_filtergraph(
    voice_audio_path: str | Path,
    spec: EditSpec,
    *,
    sfx_root: Path = SFX_ROOT,
) -> tuple[list[str], str, AudioMixValidation]:
    """Build deterministic FFmpeg input args + amix/adelay + -14 LUFS loudnorm filtergraph."""
    validation = validate_audio_mix(spec, sfx_root=sfx_root)
    if validation.errors:
        raise ValueError("; ".join(err.message for err in validation.errors))

    lufs = float(spec.audio.normalize_lufs or -14.0)
    duration = max(float(spec.duration_sec or 0.0), 0.1)

    inputs: list[str] = ["-i", str(voice_audio_path)]
    chains: list[str] = [
        "[0:a]aresample=48000,aformat=channel_layouts=stereo[voice]"
    ]
    mix_labels: list[str] = ["[voice]"]
    next_input_idx = 1

    if validation.resolved_music_bed is not None:
        music_vol = clamp_music_volume(spec.audio_mix.music_volume)
        inputs += ["-stream_loop", "-1", "-i", str(validation.resolved_music_bed)]
        fade_start = max(0.0, duration - 0.8)
        chains.append(
            f"[{next_input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"volume={music_vol:.3f},afade=t=out:st={fade_start:.3f}:d=0.800[bed]"
        )
        mix_labels.append("[bed]")
        next_input_idx += 1

    for idx, (cue, sfx_path, clamped_vol) in enumerate(validation.resolved_cues):
        delay_ms = max(0, int(round(float(cue.at_sec) * 1000.0)))
        inputs += ["-i", str(sfx_path)]
        chains.append(
            f"[{next_input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"volume={clamped_vol:.3f},adelay={delay_ms}|{delay_ms}[sfx{idx}]"
        )
        mix_labels.append(f"[sfx{idx}]")
        next_input_idx += 1

    if len(mix_labels) == 1:
        chains.append(f"[voice]loudnorm=I={lufs}:TP=-1.5:LRA=11[outa]")
    else:
        joined = "".join(mix_labels)
        chains.append(
            f"{joined}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"loudnorm=I={lufs}:TP=-1.5:LRA=11[outa]"
        )

    return inputs, ";".join(chains), validation


def mix_audio_with_sfx(
    voice_audio_path: str | Path,
    spec: EditSpec,
    out_m4a: str | Path,
    *,
    sfx_root: Path = SFX_ROOT,
) -> tuple[Path, AudioMixValidation]:
    """Execute deterministic FFmpeg mix of voice + optional music_bed + SFX cues."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")

    out_path = Path(out_m4a)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    input_args, filtergraph, validation = build_audio_mix_filtergraph(
        voice_audio_path, spec, sfx_root=sfx_root
    )

    cmd = [
        ffmpeg_bin,
        "-y",
        *input_args,
        "-filter_complex",
        filtergraph,
        "-map",
        "[outa]",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio mix failed ({result.returncode}):\n{result.stderr[-3000:]}")
    return out_path, validation
