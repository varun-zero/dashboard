# Vendored PulseCut bridge

This folder vendors the PulseCut pieces that the `engine: "pulsecut"` adapter in
`../pipeline/pulsecut_engine.py` actually uses, so this repository can render
without a separate PulseCut checkout.

## Contents

- `pulsecut-render.rs` — source of the headless JSON-job renderer added to
  PulseCut's `pulsecut-render` crate. It calls the real
  `pulsecut_render::Renderer::args()` and exposes:
  - `pulsecut-render --job <job.json>` (full native render)
  - `pulsecut-render --job <job.json> --args-only` (ffmpeg argv only; used by
    the Python adapter so our ASS caption styling is preserved)
  - 2 Cargo unit tests (safe-zone clamp, job JSON roundtrip)
- `bin/pulsecut-render.exe` — prebuilt Windows release binary.
- `bin/pulsecut.exe` — PulseCut app, used by the detached
  `POST /api/queue/clips/{id}/open-in-pulsecut` NLE escape hatch.
- `bin/pulsecut-agent.exe` — PulseCut agent CLI (kept for parity).

## Upstream integration

The same `pulsecut-render.rs` source is committed upstream in
`varun-zero/pulsecut` at `crates/render/src/bin/pulsecut-render.rs`, together
with `serde_json` added to `crates/render/Cargo.toml`. To rebuild from source:

```powershell
cd C:\Users\varun\pulsecut
cargo build --release -p pulsecut-render --bin pulsecut-render -p pulsecut-agent -p pulsecut
Copy-Item target\release\pulsecut-render.exe `
  C:\Users\varun\Projects\yt-command-center\editor\pulsecut_bridge\bin\ -Force
```

## Precedence

`resolve_binaries()` prefers these vendored binaries. If they are missing it
falls back to `PULSECUT_ROOT` (default `../pulsecut`) and the sibling
`C:\Users\varun\pulsecut` checkout. If neither exists, `/api/health` reports
`pulsecut_available: false` and the other engines keep working normally.

## Boundaries

PulseCut remains only the native timeline/export backend. Research discovery,
SQLite memory, post-mortems, `spec_linter.py`, the Gemini Check Packet,
contact sheets, and YouTube OAuth stay exclusively in yt-command-center.
