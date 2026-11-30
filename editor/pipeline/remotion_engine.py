"""Serve prepared media locally and drive the Remotion CLI renderer."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from editor.pipeline.hyperframes_engine import check_node_version
from editor.pipeline.spec_schema import EditSpec

ROOT_DIR = Path(__file__).resolve().parents[2]
REMOTION_DIR = ROOT_DIR / "editor" / "remotion"
THEMES_DIR = ROOT_DIR / "editor" / "themes"
WORK_DIR = ROOT_DIR / "editor" / "work"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args) -> None:  # pragma: no cover - noise suppression
        return

    def send_head(self):
        """Add byte-range support so Chromium can seek video frames exactly."""
        range_header = self.headers.get("Range")
        path = Path(self.translate_path(self.path))
        if not range_header or not path.is_file():
            return super().send_head()
        match = re.match(r"bytes=(\d+)-(\d*)", range_header.strip())
        if not match:
            return super().send_head()
        size = path.stat().st_size
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else size - 1
        if start >= size or end < start:
            self.send_error(416, "Requested range not satisfiable")
            return None
        end = min(end, size - 1)
        handle = path.open("rb")
        handle.seek(start)
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(206)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return handle


def _link_or_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def _npx_bin() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _browser_executable() -> str | None:
    configured = os.getenv("REMOTION_BROWSER_EXECUTABLE")
    if configured and Path(configured).is_file():
        return configured
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
    ]
    return next((str(path) for path in candidates if path.is_file()), None)


def build_remotion_props(spec: EditSpec, video_url: str, audio_url: str | None) -> dict:
    theme_path = THEMES_DIR / f"{spec.theme}.json"
    if not theme_path.exists():
        raise FileNotFoundError(f"Unknown theme '{spec.theme}': {theme_path}")
    theme = json.loads(theme_path.read_text(encoding="utf-8"))
    data = spec.model_dump()
    data.update(
        {
            "video_url": video_url,
            "audio_url": audio_url,
            "theme_data": theme,
            "duration_sec": spec.duration_sec or 4.0,
        }
    )
    return data


def render_with_remotion(spec: EditSpec, out_mp4: Path) -> Path:
    """Render via Remotion with a short-lived loopback HTTP server for media."""
    check_node_version()
    video_path = Path(spec.prepared_video_path or spec.source_video_path)
    if not video_path.is_file():
        raise FileNotFoundError(f"Prepared video not found: {video_path}")

    serve_dir = WORK_DIR / "remotion-serve" / spec.resolved_basename()
    serve_dir.mkdir(parents=True, exist_ok=True)
    video_asset = serve_dir / "prepared.mp4"
    _link_or_copy(video_path, video_asset)

    audio_asset: Path | None = None
    if spec.prepared_audio_path and Path(spec.prepared_audio_path).is_file():
        audio_asset = serve_dir / "voice.m4a"
        _link_or_copy(Path(spec.prepared_audio_path), audio_asset)

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(_QuietHandler, directory=str(serve_dir))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]

    try:
        props = build_remotion_props(
            spec,
            video_url=f"http://127.0.0.1:{port}/prepared.mp4",
            audio_url=f"http://127.0.0.1:{port}/voice.m4a" if audio_asset else None,
        )
        props_path = serve_dir / "props.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            _npx_bin(), "remotion", "render",
            "src/index.ts", "ShortMaster", str(out_mp4.resolve()),
            f"--props={props_path.resolve()}",
            "--codec=h264",
            "--image-format=jpeg",
            "--log=error",
            "--timeout=120000",
            "--concurrency=2",
        ]
        browser = _browser_executable()
        if browser:
            cmd.append(f"--browser-executable={browser}")
        result = subprocess.run(cmd, cwd=str(REMOTION_DIR), capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"Remotion render failed:\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}"
            )
        if not out_mp4.is_file() or out_mp4.stat().st_size == 0:
            raise RuntimeError(f"Remotion produced no MP4 at {out_mp4}")
        return out_mp4
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
