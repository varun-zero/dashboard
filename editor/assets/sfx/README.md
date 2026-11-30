# Custom Local SFX & Music Beds Pack (`editor/assets/sfx/`)

Drop royalty-free `.wav` or `.mp3` files into the category folders below and reference them by manifest ID or relative path inside `EditSpec.audio_mix`.

## Folder Structure
- `whoosh/` — subtle card/cut whooshes
- `pop/` — caption/callout pops
- `impact/` — low sub hits for major reveals
- `ui_click/` — subtle tech/UI clicks (ideal for `ByteCutsFM`)
- `riser/` — short 0.5–1.5s tension risers
- `ding/` — single chime for validated numbers/tips
- `transition/` — rare scene-change accents (hard cuts remain default)
- `music_beds/` — low-level ambient loops (`0.05–0.10` volume, default `0.08`)

## Mixing & Guardrail Rules
- **Path confinement:** All SFX and music beds MUST live inside `editor/assets/sfx/`. Any `..` traversal or external path is blocked before FFmpeg runs.
- **Missing files:** Missing audio files are skipped cleanly with a warning instead of crashing a render.
- **Volume clamping:**
  - `music_volume`: `0.05–0.10` (default `0.08`)
  - Speech SFX (`in_gap: false`): `0.15–0.35` (default `0.25`)
  - Gap SFX (`in_gap: true`): `0.40–0.60` (default `0.45`)
- **Anti-spam guardrails:**
  - `bytecutsfm`: max 1 SFX per 3 seconds
  - All channels: max 8 total SFX per 45s Short
  - Warning on cues `< 1.0s` (unless `allow_intro_sfx: true`) or in the final `1.5s`
- **Final master loudness:** Always normalized to `-14 LUFS` via FFmpeg `loudnorm`.
