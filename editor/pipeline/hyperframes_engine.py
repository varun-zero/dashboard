import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from editor.pipeline.spec_schema import EditSpec

ROOT_DIR = Path(__file__).resolve().parents[2]
HF_DIR = ROOT_DIR / "editor" / "hyperframes"
THEMES_DIR = ROOT_DIR / "editor" / "themes"

# Hardcoded YouTube Shorts safe-zone padding (1080x1920)
SAFE_TOP = 230
SAFE_BOTTOM = 590
SAFE_LEFT = 48
SAFE_RIGHT = 175

MIN_NODE_MAJOR = 22


def _npx_bin() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _hf_cmd(*args: str) -> list[str]:
    """Invoke the project-local HyperFrames CLI regardless of the caller's cwd."""
    return [_npx_bin(), "--prefix", str(HF_DIR), "hyperframes", *args]


def check_node_version() -> tuple[int, str]:
    """Fail early with a clear message when Node is older than 22."""
    node = shutil.which("node") or "node"
    result = subprocess.run([node, "--version"], capture_output=True, text=True)
    version = (result.stdout or result.stderr).strip()
    match = re.search(r"v?(\d+)", version)
    major = int(match.group(1)) if match else 0
    if major < MIN_NODE_MAJOR:
        raise RuntimeError(
            f"HyperFrames requires Node.js >= {MIN_NODE_MAJOR}; found {version or 'unknown'}.\n"
            "Install Node 22+ (winget install OpenJS.NodeJS.LTS) and open a fresh terminal."
        )
    return major, version


def _chunk_captions(words: list[dict], chunk_size: int = 3) -> list[dict]:
    chunks = []
    for i in range(0, len(words), chunk_size):
        group = words[i : i + chunk_size]
        if not group:
            continue
        chunks.append({
            "start": group[0]["start"],
            "end": max(group[-1]["end"], group[0]["start"] + 0.15),
            "words": group,
        })
    return chunks


def build_hyperframes_project(spec: EditSpec, build_dir: Path) -> Path:
    build_dir.mkdir(parents=True, exist_ok=True)
    theme_path = THEMES_DIR / f"{spec.theme}.json"
    if not theme_path.exists():
        raise FileNotFoundError(f"Unknown theme '{spec.theme}': {theme_path}")
    theme = json.loads(theme_path.read_text(encoding="utf-8"))

    video_src = Path(spec.prepared_video_path or spec.source_video_path)
    video_dst = build_dir / "source.mp4"
    shutil.copy2(video_src, video_dst)

    audio_tag = ""
    if spec.prepared_audio_path and Path(spec.prepared_audio_path).exists():
        audio_dst = build_dir / "voice.m4a"
        shutil.copy2(spec.prepared_audio_path, audio_dst)
        audio_tag = (
            f'<audio id="voice-track" src="./voice.m4a" '
            f'data-start="0" data-duration="{spec.duration_sec:.2f}" '
            f'data-track-index="1" data-volume="1"></audio>'
        )

    bgm_tag = ""
    if spec.audio.bgm_path and Path(spec.audio.bgm_path).exists():
        bgm_ext = Path(spec.audio.bgm_path).suffix or ".mp3"
        bgm_dst = build_dir / f"bgm{bgm_ext}"
        shutil.copy2(spec.audio.bgm_path, bgm_dst)
        bgm_tag = (
            f'<audio id="bgm-track" src="./{bgm_dst.name}" '
            f'data-start="0" data-duration="{spec.duration_sec:.2f}" '
            f'data-track-index="2" data-volume="{spec.audio.bgm_volume}"></audio>'
        )

    chunks = _chunk_captions([w.model_dump() for w in spec.captions], chunk_size=3)
    caption_nodes = []
    caption_tweens = []
    for idx, ch in enumerate(chunks):
        cid = f"cap-{idx}"
        word_spans = "".join(
            f'<span class="cap-word" id="{cid}-w{wi}">{html.escape(w["word"])}</span> '
            for wi, w in enumerate(ch["words"])
        )
        caption_nodes.append(f'<div class="caption-line" id="{cid}">{word_spans.strip()}</div>')
        caption_tweens.append(
            f'tl.set("#{cid}", {{ opacity: 1, y: 0 }}, {ch["start"]:.3f});'
            f'tl.set("#{cid}", {{ opacity: 0 }}, {ch["end"]:.3f});'
        )
        for wi, w in enumerate(ch["words"]):
            caption_tweens.append(
                f'tl.to("#{cid}-w{wi}", {{ color: "{theme["accent_color"]}", scale: 1.08, duration: 0.08 }}, {w["start"]:.3f});'
                f'tl.to("#{cid}-w{wi}", {{ color: "{theme["text_color"]}", scale: 1.0, duration: 0.08 }}, {w["end"]:.3f});'
            )

    hook_html = ""
    hook_tweens = ""
    if spec.hook.headline and spec.hook.duration_sec > 0:
        hook_html = f"""
        <div id="hook-card" class="hook-card">
          <div class="hook-headline">{html.escape(spec.hook.headline)}</div>
          {f'<div class="hook-subtext">{html.escape(spec.hook.subtext)}</div>' if spec.hook.subtext else ''}
        </div>
        """
        exit_t = max(spec.hook.duration_sec - 0.35, 0.2)
        hook_tweens = f"""
        tl.from("#hook-card", {{ y: -28, opacity: 0, duration: 0.35, ease: "power3.out" }}, 0);
        tl.to("#hook-card", {{ y: -18, opacity: 0, duration: 0.3, ease: "power2.in" }}, {exit_t:.3f});
        """

    gsap_local = HF_DIR / "node_modules" / "gsap" / "dist" / "gsap.min.js"
    if gsap_local.exists():
        shutil.copy2(gsap_local, build_dir / "gsap.min.js")
        gsap_script = '<script src="./gsap.min.js"></script>'
    else:
        gsap_script = '<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>'

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{html.escape(spec.resolved_basename())}</title>
  {gsap_script}
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #0F1115; font-family: {theme["font_family"]}; }}
    [data-composition-id="short-master"] {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; }}
    .video-stage {{ position: absolute; inset: 0; overflow: hidden; z-index: 1; }}
    .video-stage video {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .safe-overlay {{
      position: relative; z-index: 10; width: 100%; height: 100%;
      padding: {SAFE_TOP}px {SAFE_RIGHT}px {SAFE_BOTTOM}px {SAFE_LEFT}px;
      display: flex; flex-direction: column; justify-content: space-between;
    }}
    .progress-bar {{ position: absolute; top: 0; left: 0; height: 8px; width: 100%; background: {theme["accent_color"]}; transform-origin: left center; transform: scaleX(0); z-index: 30; }}
    .hook-card {{
      background: {theme["hook_bg"]}; border: 2px solid {theme["accent_color"]};
      border-radius: 14px; padding: 24px 28px; color: {theme["text_color"]};
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
    }}
    .hook-headline {{ font-size: 48px; font-weight: 800; line-height: 1.15; letter-spacing: -0.02em; }}
    .hook-subtext {{ margin-top: 10px; font-size: 28px; opacity: 0.88; font-weight: 500; }}
    .captions-slot {{ position: relative; min-height: 160px; display: flex; align-items: flex-end; justify-content: center; }}
    .caption-line {{
      position: absolute; bottom: 0; left: 0; right: 0; text-align: center; opacity: 0;
      font-size: 56px; font-weight: 900; line-height: 1.18; color: {theme["text_color"]};
      text-shadow: 0 4px 14px rgba(0, 0, 0, 0.9), 0 0 4px rgba(0, 0, 0, 0.95);
    }}
    .cap-word {{ display: inline-block; margin: 0 5px; transform-origin: center bottom; }}
  </style>
</head>
<body>
  <div id="short-master"
       data-composition-id="short-master"
       data-width="1080"
       data-height="1920"
       data-fps="{spec.fps}"
       data-duration="{spec.duration_sec:.2f}">
    <div id="video-wrapper" class="video-stage">
      <video id="main-video" src="./source.mp4" muted playsinline
             data-start="0" data-duration="{spec.duration_sec:.2f}" data-track-index="0"></video>
    </div>
    {audio_tag}
    {bgm_tag}
    <div id="progress-bar" class="progress-bar"></div>
    <div class="safe-overlay">
      <div class="hook-slot">{hook_html}</div>
      <div class="captions-slot">
        {''.join(caption_nodes)}
      </div>
    </div>
  </div>
  <script>
    window.__timelines = window.__timelines || {{}};
    const tl = gsap.timeline({{ paused: true }});
    tl.to("#video-wrapper", {{ scale: 1.04, duration: {spec.duration_sec:.2f}, ease: "none" }}, 0);
    tl.to("#progress-bar", {{ scaleX: 1, duration: {spec.duration_sec:.2f}, ease: "none" }}, 0);
    {hook_tweens}
    {''.join(caption_tweens)}
    window.__timelines["short-master"] = tl;
  </script>
</body>
</html>
"""
    index_html = build_dir / "index.html"
    index_html.write_text(doc, encoding="utf-8")
    return build_dir


def _resolve_render_output(out_mp4: Path, build_dir: Path) -> Path:
    """Normalize CLI output behavior (direct file vs render directory)."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if out_mp4.is_file() and out_mp4.stat().st_size > 0:
        return out_mp4
    if out_mp4.is_dir():
        candidates = sorted(out_mp4.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            target = out_mp4.with_suffix(".mp4") if out_mp4.suffix != ".mp4" else out_mp4 / "render.mp4"
            shutil.copy2(candidates[0], target)
            return target
    renders_dir = build_dir / "renders"
    if renders_dir.is_dir():
        candidates = sorted(renders_dir.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            shutil.copy2(candidates[0], out_mp4)
            return out_mp4
    raise RuntimeError(f"HyperFrames render produced no MP4 at {out_mp4}")


def render_with_hyperframes(spec: EditSpec, out_mp4: Path, skip_check: bool = False) -> Path:
    check_node_version()
    build_dir = HF_DIR / "builds" / spec.resolved_basename()
    build_hyperframes_project(spec, build_dir)

    # 1. Static lint + layout/contrast gate
    lint = subprocess.run(
        _hf_cmd("lint"), cwd=str(build_dir), capture_output=True, text=True
    )
    if lint.returncode != 0:
        raise RuntimeError(f"HyperFrames lint failed:\n{lint.stdout}\n{lint.stderr}")
    if not skip_check:
        check_res = subprocess.run(
            _hf_cmd("check", "--json"),
            cwd=str(build_dir),
            capture_output=True,
            text=True,
        )
        if check_res.returncode != 0:
            raise RuntimeError(
                f"HyperFrames check failed:\n{check_res.stdout}\n{check_res.stderr}"
            )
        (build_dir / "check-report.json").write_text(
            check_res.stdout or "", encoding="utf-8"
        )

    # 2. Render deterministic MP4
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    render = subprocess.run(
        _hf_cmd(
            "render",
            "--quality", spec.quality,
            "--fps", str(spec.fps),
            "-o", str(out_mp4.resolve()),
        ),
        cwd=str(build_dir),
        capture_output=True,
        text=True,
    )
    if render.returncode != 0:
        raise RuntimeError(
            f"HyperFrames render failed:\n{render.stdout[-3000:]}\n{render.stderr[-3000:]}"
        )
    return _resolve_render_output(out_mp4, build_dir)
