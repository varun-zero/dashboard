"""Three-tier native Rust acceleration bridge (PyO3 -> warm stdio worker -> Python fallback).

Execution priority:
  1. In-process PyO3 extension module (`import ytcc_core`) compiled via `maturin develop --release`.
     Zero subprocess or IPC overhead; releases the Python GIL during large scan filtering & scoring.
  2. Standalone warm NDJSON stdio binary (`rust_core/target/release/ytcc-core --serve` or `YTCC_CORE_BIN`).
  3. Clean `None` return so callers run the identical pure-Python fallback transparently.
"""
from __future__ import annotations

import atexit
import importlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[3]

_PYO3_SENTINEL = object()
_PYO3_MOD: Any = _PYO3_SENTINEL
_PYO3_LOCK = threading.Lock()


def _rust_disabled() -> bool:
    return os.getenv("YTCC_DISABLE_RUST", "").strip().lower() in {"1", "true", "yes"}


def get_pyo3_module(*, reload: bool = False) -> Any | None:
    """Return the native in-process PyO3 `ytcc_core` module if installed."""
    global _PYO3_MOD
    if _rust_disabled():
        return None
    with _PYO3_LOCK:
        if not reload and _PYO3_MOD is not _PYO3_SENTINEL:
            return _PYO3_MOD
        try:
            _PYO3_MOD = importlib.import_module("ytcc_core")
        except Exception:
            _PYO3_MOD = None
        return _PYO3_MOD


def resolve_rust_core_bin() -> Path | None:
    """Locate the compiled standalone `ytcc-core` release binary if present."""
    configured = (os.getenv("YTCC_CORE_BIN") or "").strip()
    exe_name = "ytcc-core.exe" if os.name == "nt" else "ytcc-core"
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend(
        [
            ROOT_DIR / "rust_core" / "target" / "release" / exe_name,
            ROOT_DIR / "rust_core" / "target" / "debug" / exe_name,
            ROOT_DIR / "editor" / "pulsecut_bridge" / "bin" / exe_name,
        ]
    )
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            if resolved.is_file():
                return resolved
        except OSError:
            continue
    return None


def get_rust_backend_mode() -> str:
    """Return the active execution transport: 'pyo3', 'stdio', or 'python'."""
    if _rust_disabled():
        return "python"
    if get_pyo3_module() is not None:
        return "pyo3"
    if resolve_rust_core_bin() is not None:
        return "stdio"
    return "python"


def is_rust_core_available() -> bool:
    return get_rust_backend_mode() in {"pyo3", "stdio"}


class _RustWorker:
    """Thread-safe warm subprocess wrapper for `ytcc-core --serve`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._bin_path: Path | None = None
        self._req_id = 0

    def _close_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        for stream in (proc.stdin, proc.stdout):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _ensure_started_locked(self, bin_path: Path) -> subprocess.Popen[str] | None:
        if self._proc is not None and self._proc.poll() is None and self._bin_path == bin_path:
            return self._proc
        self._close_locked()
        try:
            # Windows cannot exec a shebang script directly; route .py workers
            # through the current interpreter so the cross-platform test mock
            # and any script-based stdio worker behave identically.
            argv = (
                [sys.executable, str(bin_path), "--serve"]
                if bin_path.suffix.lower() == ".py"
                else [str(bin_path), "--serve"]
            )
            self._proc = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                bufsize=1,
            )
            self._bin_path = bin_path
            return self._proc
        except OSError:
            self._proc = None
            return None

    def call(
        self,
        op: str,
        payload: dict[str, Any],
        *,
        bin_override: Path | None = None,
    ) -> dict[str, Any] | None:
        bin_path = bin_override or resolve_rust_core_bin()
        if bin_path is None:
            return None

        with self._lock:
            proc = self._ensure_started_locked(bin_path)
            if proc is None or proc.stdin is None or proc.stdout is None:
                return None

            self._req_id += 1
            req = {"id": self._req_id, "op": op, "payload": payload}
            try:
                proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    self._close_locked()
                    return None
                resp = json.loads(line)
                if not isinstance(resp, dict) or not resp.get("ok"):
                    return None
                result = resp.get("result")
                return result if isinstance(result, dict) else None
            except Exception:
                self._close_locked()
                return None


_WORKER = _RustWorker()
atexit.register(_WORKER.close)


def _call_pyo3(mod: Any, op: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    try:
        if op == "score_leads" and hasattr(mod, "score_leads"):
            res = mod.score_leads(payload)
        elif op == "filter_stage1" and hasattr(mod, "filter_stage1_metadata"):
            res = mod.filter_stage1_metadata(payload)
        elif hasattr(mod, "dispatch_op"):
            res = mod.dispatch_op(op, payload)
        else:
            return None
        return res if isinstance(res, dict) else None
    except Exception:
        return None


def call_rust_clip_score(
    views_per_day: float,
    outlier_ratio: float,
    duration_sec: int,
    age_days: float | None,
    title: str,
    width: int = 0,
    height: int = 0,
    likes: int = 0,
    views: int = 0,
) -> tuple[float, list[str]] | None:
    """Invoke the zero-JSON PyO3 `compute_clip_score` binding directly when available."""
    mod = get_pyo3_module()
    if mod is None or not hasattr(mod, "compute_clip_score"):
        return None
    try:
        score, reasons = mod.compute_clip_score(
            float(views_per_day),
            float(outlier_ratio),
            int(duration_sec),
            float(age_days) if age_days is not None else None,
            str(title or ""),
            int(width),
            int(height),
            int(likes),
            int(views),
        )
        return float(score), [str(r) for r in reasons]
    except Exception:
        return None


def call_rust(op: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Invoke a native Rust operation (PyO3 first, then stdio worker), returning None if unavailable."""
    if _rust_disabled():
        return None
    mod = get_pyo3_module()
    if mod is not None:
        res = _call_pyo3(mod, op, payload)
        if res is not None:
            return res
    return _WORKER.call(op, payload)
