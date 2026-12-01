"""Line-delimited JSON-RPC agent shim for the PulseCut engine adapter.

This is the `cut-agent` equivalent used by yt-command-center: it composes,
mutates, saves, and prepares render jobs for a .pulsecut timeline document.
It never imports FastAPI or touches the channel-ops database.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from editor.pipeline.spec_schema import EditSpec  # noqa: E402
from editor.pipeline.pulsecut_project import (  # noqa: E402
    build_project,
    mutate_hook,
    shift_timeline,
)

TOOLS = [
    {"name": "pulsecut_health", "description": "Agent health", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "pulsecut_compose", "description": "EditSpec -> timeline project", "inputSchema": {"type": "object", "properties": {"spec": {"type": "object"}, "output": {"type": "string"}}}},
    {"name": "pulsecut_save", "description": "Save timeline JSON", "inputSchema": {"type": "object", "properties": {"project": {"type": "object"}, "path": {"type": "string"}}}},
    {"name": "pulsecut_mutate_hook", "description": "Visual hook card swap", "inputSchema": {"type": "object", "properties": {"project": {"type": "object"}, "headline": {"type": "string"}, "subtext": {"type": "string"}, "duration_sec": {"type": "number"}}}},
    {"name": "pulsecut_shift", "description": "Ripple-shift captions and SFX", "inputSchema": {"type": "object", "properties": {"project": {"type": "object"}, "delta": {"type": "number"}}}},
    {"name": "pulsecut_render_job", "description": "Build headless render job JSON", "inputSchema": {"type": "object", "properties": {"project": {"type": "object"}, "input": {"type": "string"}, "output": {"type": "string"}, "ass": {"type": "string"}, "job_path": {"type": "string"}}}},
]


def _text_result(payload: object) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}


def call_tool(name: str, args: dict) -> dict:
    if name == "pulsecut_health":
        return _text_result({"ok": True, "engine": "pulsecut-agent-bridge"})
    if name == "pulsecut_compose":
        spec = EditSpec.model_validate(args["spec"])
        return _text_result(build_project(spec, args.get("output", "")))
    if name == "pulsecut_save":
        path = Path(args["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(args["project"], ensure_ascii=False, indent=2), encoding="utf-8")
        return _text_result({"saved": True, "path": str(path)})
    if name == "pulsecut_mutate_hook":
        return _text_result(mutate_hook(
            args["project"],
            str(args.get("headline", "")),
            str(args.get("subtext", "")),
            float(args.get("duration_sec", 2.8)),
        ))
    if name == "pulsecut_shift":
        return _text_result(shift_timeline(args["project"], float(args.get("delta", 0))))
    if name == "pulsecut_render_job":
        project = args["project"]
        template_id = str(project.get("template") or "podcast_wide_blur")
        cfg = {
            "width": 1080, "height": 1920, "fps": 30,
            "encoder": "x264", "burn_captions": True,
            "caption_style": "clean", "subtitle_font": "Inter",
            "font_file": "", "framing": "static", "face_model": "",
            "template": template_id, "watermark": "",
            "subtitle_size": 68, "safe_zone_top": 288, "safe_zone_bottom": 672,
            "max_duration_secs": 60, "crf": 18,
        }
        job = {
            "input": args["input"],
            "output": args["output"],
            "ass": args["ass"],
            "words": [],
            "edl": {"clip_id": "pulsecut", "version": 0, "ops": []},
            "cfg": cfg,
            "trim_start_ms": 0,
        }
        job_path = Path(args["job_path"])
        job_path.parent.mkdir(parents=True, exist_ok=True)
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        return _text_result({"job": str(job_path)})
    raise KeyError(f"Unknown tool: {name}")


def handle(request: dict) -> dict | None:
    method = request.get("method")
    rid = request.get("id")
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "pulsecut-agent-bridge", "version": "1.0.0"},
        }}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params") or {}
        try:
            result = call_tool(str(params.get("name", "")), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": rid, "result": result}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            response = handle(request)
        except Exception as exc:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
