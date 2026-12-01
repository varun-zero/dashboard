"""PulseCut third-engine adapter: JSON-RPC timeline editing + headless render.

The channel-ops brain (research, memory, linter, Gemini packet, contact sheet,
OAuth) stays in yt-command-center. PulseCut is used only for timeline mutation
and the native FFmpeg-based export built from pulsecut-render's argument builder.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
WORK_DIR = ROOT_DIR / "editor" / "work"
AGENT_SHIM = ROOT_DIR / "editor" / "pulsecut_agent_rpc.py"
VENDOR_BIN_DIR = ROOT_DIR / "editor" / "pulsecut_bridge" / "bin"

DEFAULT_ROOT = "../pulsecut"


def resolve_pulsecut_root() -> Path | None:
    configured = os.getenv("PULSECUT_ROOT", DEFAULT_ROOT)
    candidates = [
        Path(configured),
        ROOT_DIR / configured,
        ROOT_DIR.parent / configured,
        ROOT_DIR.parent.parent / "pulsecut",
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        if (resolved / "target" / "release").is_dir():
            return resolved
    return None


def resolve_binaries() -> dict[str, Path]:
    names = {
        "render": "pulsecut-render.exe" if os.name == "nt" else "pulsecut-render",
        "app": "pulsecut.exe" if os.name == "nt" else "pulsecut",
        "agent": "pulsecut-agent.exe" if os.name == "nt" else "pulsecut-agent",
    }
    binaries = {key: VENDOR_BIN_DIR / name for key, name in names.items()}
    if binaries["render"].is_file() and binaries["app"].is_file():
        return binaries

    root = resolve_pulsecut_root()
    if root is None:
        raise RuntimeError(
            "PulseCut is not available. Vendored binaries are missing and no PULSECUT_ROOT "
            "checkout was found. Place the repo at ../pulsecut and build with: "
            "cargo build --release -p pulsecut-render -p pulsecut-agent -p pulsecut"
        )
    release = root / "target" / "release"
    binaries = {key: release / name for key, name in names.items()}
    if not binaries["render"].is_file():
        raise RuntimeError(f"PulseCut renderer is not built: {binaries['render']}")
    if not binaries["app"].is_file():
        raise RuntimeError(f"PulseCut app is not built: {binaries['app']}")
    return binaries


def project_path_for(spec: Any) -> Path:
    return WORK_DIR / f"{spec.resolved_basename()}.pulsecut"


def compose_project_from_spec(spec_path: Path, project_path: Path) -> Path:
    """Create a .pulsecut timeline from an EditSpec without rendering."""
    from editor.pipeline.spec_schema import EditSpec

    spec = EditSpec.model_validate_json(Path(spec_path).read_text(encoding="utf-8-sig"))
    with PulsecutAgent() as agent:
        project = agent.tool("pulsecut_compose", {
            "spec": spec.model_dump(mode="json"),
            "output": str(ROOT_DIR / "storage" / "ready_edits" / f"{spec.resolved_basename()}.mp4"),
        })
        agent.tool("pulsecut_save", {"project": project, "path": str(project_path)})
    return project_path


class PulsecutAgent:
    """Line-delimited JSON-RPC stdio client with timeouts and guaranteed cleanup."""

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self.proc: subprocess.Popen | None = None
        self._lines: queue.Queue[str] = queue.Queue()
        self._reader: threading.Thread | None = None

    def __enter__(self) -> "PulsecutAgent":
        if not AGENT_SHIM.is_file():
            raise RuntimeError(f"PulseCut agent shim missing: {AGENT_SHIM}")
        self.proc = subprocess.Popen(
            [sys.executable, str(AGENT_SHIM)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._reader = threading.Thread(target=self._read_stdout, daemon=True)
        self._reader.start()
        return self

    def _read_stdout(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            self._lines.put(line.rstrip("\n"))

    def call(self, method: str, params: dict | None = None) -> Any:
        if not self.proc or not self.proc.stdin:
            raise RuntimeError("PulseCut agent is not running")
        rid = int(threading.get_ident() % 1_000_000) + 1
        request = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        try:
            line = self._lines.get(timeout=self.timeout)
        except queue.Empty as exc:
            self.close()
            raise RuntimeError(f"PulseCut agent timed out on {method}") from exc
        response = json.loads(line)
        if "error" in response:
            raise RuntimeError(f"PulseCut agent error: {response['error']}")
        return response.get("result")

    def tool(self, name: str, arguments: dict) -> Any:
        result = self.call("tools/call", {"name": name, "arguments": arguments})
        text = (result or {}).get("content", [{}])[0].get("text", "{}")
        return json.loads(text)

    def close(self) -> None:
        if self.proc:
            if self.proc.stdin:
                try:
                    self.proc.stdin.close()
                except Exception:
                    pass
            try:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()
            self.proc = None

    def __exit__(self, *_args: Any) -> None:
        self.close()


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    centis = int(round(seconds * 100))
    hours, centis = divmod(centis, 360000)
    minutes, centis = divmod(centis, 6000)
    secs, centis = divmod(centis, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{centis:02d}"


def build_ass(spec: Any, chunks: list[dict[str, Any]]) -> str:
    """Safe-zone ASS captions with dark pills and #F59E0B active-word highlight."""
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n"
        "WrapStyle: 2\n\n[V4+ Styles]\n"
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
        "Alignment,MarginL,MarginR,MarginV,Encoding\n"
        "Style: Default,Inter,56,&H00FFFFFF,&H000B9EF5,&H00000000,&H00150F0B,-1,0,0,0,100,100,0,0,3,0,0,2,48,192,672,1\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    )
    lines: list[str] = []
    for chunk in chunks:
        parts: list[str] = []
        for word in chunk["words"]:
            dur_cs = max(1, int(round((float(word["end"]) - float(word["start"])) * 100)))
            text = str(word["word"]).replace("{", "(").replace("}", ")")
            parts.append(r"{\k%d}%s " % (dur_cs, text))
        body = "".join(parts).rstrip()
        lines.append(
            f"Dialogue: 0,{_ass_time(chunk['start'])},{_ass_time(chunk['end'])},Default,,0,0,0,,{body}\n"
        )
    return header + "".join(lines)


def render_with_pulsecut(
    spec: Any,
    out_mp4: Path,
    project_out: Path,
    existing_project: dict[str, Any] | None = None,
) -> Path:
    """Compose -> save .pulsecut -> native headless export -> contact-sheet-ready MP4."""
    from editor.pipeline.caption_chunker import chunk_captions

    binaries = resolve_binaries()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    project_out.parent.mkdir(parents=True, exist_ok=True)

    with PulsecutAgent() as agent:
        if existing_project is None:
            project = agent.tool("pulsecut_compose", {
                "spec": spec.model_dump(mode="json"),
                "output": str(out_mp4),
            })
        else:
            project = existing_project
        agent.tool("pulsecut_save", {"project": project, "path": str(project_out)})

        chunks = chunk_captions(spec.captions)
        ass_path = project_out.with_suffix(".ass")
        ass_path.write_text(build_ass(spec, chunks), encoding="utf-8")

        job_path = project_out.with_suffix(".render.json")
        agent.tool("pulsecut_render_job", {
            "project": project,
            "input": spec.prepared_video_path or spec.source_video_path,
            "output": str(out_mp4.with_name(out_mp4.stem + "_pc_native.mp4")),
            "ass": str(ass_path),
            "job_path": str(job_path),
        })

    argv_result = subprocess.run(
        [str(binaries["render"]), "--job", str(job_path), "--args-only"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if argv_result.returncode != 0:
        raise RuntimeError(f"pulsecut-render --args-only failed: {argv_result.stderr[-2000:]}")
    argv = json.loads(argv_result.stdout)["args"]

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed or not on PATH.")
    native_out = out_mp4.with_name(out_mp4.stem + "_pc_native.mp4")
    cmd = [ffmpeg, *argv]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0 or not native_out.is_file():
        raise RuntimeError(f"PulseCut native export failed: {proc.stderr[-3000:]}")

    # Re-encode the native export for smooth browser seek + mobile playback:
    # fixed 30fps, 1s GOP, 2 B-frames, yuv420p, faststart, AAC 48kHz/192k.
    final_tmp = out_mp4.with_name(out_mp4.stem + "_pc_final.mp4")
    proc = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error", "-i", str(native_out),
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", "30", "-g", "30", "-bf", "2",
            "-c:a", "aac", "-ar", "48000", "-b:a", "192k",
            "-movflags", "+faststart", str(final_tmp),
        ],
        capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"PulseCut playback-normalize encode failed: {proc.stderr[-2000:]}")
    final_tmp.replace(out_mp4)
    native_out.unlink(missing_ok=True)
    return out_mp4
