# `ytcc-core` — Native Rust + PyO3 Acceleration Engine

`ytcc-core` accelerates the CPU-bound hot paths of `yt-command-center` (`CutsFM`) via two native transports managed automatically by `backend/app/services/rust_bridge.py`:

1. **In-Process PyO3 Extension (`import ytcc_core`) — Recommended:** Zero subprocess or JSON-pipe overhead with the Python GIL released (`py.allow_threads`) during large scan scoring and metadata filtering.
2. **Standalone Warm NDJSON Worker (`ytcc-core --serve`):** Automatic secondary native transport if only the CLI binary is compiled.
3. **Pure-Python Fallback:** Identical logic runs seamlessly whenever neither native target is compiled yet.

## Accelerated Operations

| Operation (`op` / PyO3 fn) | Source | Responsibility |
| --- | --- | --- |
| `score_leads` | `src/scoring.rs` | Velocity-first Perfect Clip Score (0–100), Shorts geometry/locale/spam filtering, creator & cohort medians, and multi-key ranking |
| `filter_stage1` / `filter_stage1_metadata` | `src/scoring.rs` | Stage-1 flat-candidate metadata pre-filtering (duration band, 9:16 guard, non-Latin/regional spam, exclude terms, ratio pre-ranking) |
| `compute_clip_score` | `src/scoring.rs` | Direct zero-JSON PyO3 binding for the velocity-first 0–100 breakout score |
| `chunk_captions` | `src/captions.rs` | Zero-drop forward-only kinetic caption chunking with No Hanging Connectors and WPS readability guards |
| `find_clips` | `src/clip_finder.rs` | Sliding sentence-bounded transcript window scoring, dead-air jump-cut planning with zoom alternation, and hook headline suggestions |
| `lint_spec` | `src/linter.rs` | Anti-AI-Slop phrase & em-dash scanning, `UNBACKED_CLAIM` numeric verification, and HookCard/callout readability gates |
| `face_crop_expr` | `src/face_crop.rs` | First-face-initialized smooth speaker tracking and FFmpeg `crop=x` piecewise expression builder |

## Build & Test Locally

```bash
# 1. Build & install the native PyO3 extension into your active Python environment (fastest)
pip install maturin
maturin develop --release --manifest-path rust_core/Cargo.toml

# 2. Or build the standalone release CLI binary + run Rust unit tests
cargo test --manifest-path rust_core/Cargo.toml
cargo build --release --manifest-path rust_core/Cargo.toml
```

Once installed, `backend/app/services/rust_bridge.py` automatically detects `ytcc_core` (PyO3) first, then `rust_core/target/release/ytcc-core` (stdio). Verify active transport on `GET /api/health` (`"rust_core_mode": "pyo3" | "stdio" | "python"`). You can override the binary path via `YTCC_CORE_BIN` or force the Python fallback with `YTCC_DISABLE_RUST=1`.
