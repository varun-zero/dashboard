# Dual-Engine Shorts Editor (HyperFrames + Remotion)

Both engines consume the **same** `EditSpec` JSON and write to the **same** output contract:

```
storage/ready_edits/<channel_slug>_<lead_id>.mp4
storage/ready_edits/<channel_slug>_<lead_id>_contact_sheet.jpg
```

That contract is what `/api/queue/local-files`, `/media`, and the Gemini modal already read, so a rendered edit appears in `/queue` without any database migration.

## 0. Prerequisites

* **Node.js 22+** (`node --version`). The CLI checks this and exits with a clear error otherwise.
  * Windows: `winget install OpenJS.NodeJS.LTS` then open a fresh terminal.
* **ffmpeg / ffprobe on PATH** (the backend already needs these).
* Python 3.11+ with the repo's backend venv (or a dedicated venv).

## 1. Install

### Windows PowerShell

```powershell
cd C:\Users\varun\Projects\yt-command-center
.\backend\.venv\Scripts\Activate.ps1
python -m pip install -r editor\requirements.txt

cd editor\hyperframes
npm install
npx hyperframes doctor --json

cd ..\remotion
npm install
npx tsc --noEmit
```

### Linux / WSL

```bash
cd yt-command-center
source backend/.venv/bin/activate
python -m pip install -r editor/requirements.txt

cd editor/hyperframes
npm install
npx hyperframes doctor --json

cd ../remotion
npm install
npx tsc --noEmit
```

`doctor --json` may report `ok: false` for **optional** checks (whisper-cpp, TTS, Docker) while
Chrome, ffmpeg, and ffprobe are all fine. Renders only need the latter three.

## 2. CLI (`editor/cli.py`)

Run from the repo root with the venv active.

### `prep` — prepare media + write EditSpec

```powershell
python editor\cli.py prep --channel tech-notes --lead 001 `
  --source "C:\clips\raw.mp4" --engine hyperframes --quality delivery `
  --layout blurred_backdrop --theme tech-ai `
  --hook-headline "THE 3-SECOND TEST" --skip-transcribe
```

```bash
python editor/cli.py prep --channel tech-notes --lead 001 \
  --source ./clips/raw.mp4 --engine remotion --quality delivery \
  --layout blurred_backdrop --theme tech-ai \
  --hook-headline "THE 3-SECOND TEST"
```

`prep` trims/concatenates cuts, strips metadata, crops optional edge watermarks, reframes to
1080x1920, normalizes audio to -14 LUFS, writes `<basename>_audio.m4a`, optionally runs
faster-whisper for word timestamps, and saves `editor/specs/<basename>.json`.

Useful flags: `--layout full_vertical|blurred_backdrop|face_track|split_screen`, `--secondary`,
`--watermark-top/bottom/left/right`, `--cuts '[{"start_sec":3,"end_sec":27}]'`, `--quality draft|delivery|high`.

### `render` — render an existing spec + contact sheet

```bash
python editor/cli.py render --spec editor/specs/tech-notes_001.json
python editor/cli.py render --spec editor/specs/tech-notes_001.json --engine remotion
```

### `qc` — contact sheet for any MP4

```bash
python editor/cli.py qc --video storage/ready_edits/tech-notes_001.mp4
```

### `run-all` — prep → render → qc

```powershell
python editor\cli.py run-all --engine hyperframes --quality draft --channel test-hf --lead 001 `
  --source <synthetic.mp4> --layout blurred_backdrop --theme tech-ai `
  --hook-headline "AI EDIT TEST" --skip-transcribe
```

```bash
python editor/cli.py run-all --engine remotion --channel test-rem --lead 002 \
  --source ./synthetic.mp4 --layout blurred_backdrop --theme tech-ai \
  --hook-headline "REMOTION TEST" --skip-transcribe
```

### `hf-catalog` — registry blocks

```bash
python editor/cli.py hf-catalog --query "kinetic captions" --json
python editor/cli.py hf-catalog --add captions
```

Blocks are installed into `editor/hyperframes/blocks/`.

## 3. Engine contracts

### HyperFrames

`index.html` is generated per clip with `data-composition-id`, `data-width="1080"`,
`data-height="1920"`, `data-fps`, `data-duration`, `data-start`, and `data-track-index`.
It registers exactly one paused GSAP timeline at `window.__timelines["short-master"]`.
There is no `Date.now()`, no `requestAnimationFrame`, no `repeat: -1`, and media elements are
never told to `.play()/.pause()/.seek()` — the renderer drives the timeline deterministically.

Before rendering, `hyperframes lint` and `hyperframes check --json` run as a layout/contrast gate
(the JSON report is saved in the build folder). Then `hyperframes render --quality ... -o ...`
runs and the output is normalized into `storage/ready_edits/<basename>.mp4`.

### Remotion

`ShortMaster.tsx` uses `calculateMetadata` to derive `durationInFrames` and fps from the spec.
A short-lived loopback HTTP server serves the prepared video/audio to Chromium so Windows local
paths never become `file://` URLs; it is always shut down in a `finally` block.

If Remotion cannot find a browser, set `REMOTION_BROWSER_EXECUTABLE` to a Chrome/Chromium binary.

## 4. Visual QC

`contact_sheet.py` extracts frames at `0.5s`, `2.0s`, `35%`, `55%`, `75%`, `92%` and stitches a
labeled 2x3 JPEG. Translucent **red** overlays mark YouTube Shorts danger zones (top 11.5%,
bottom 30%, right 15%); the **amber** rectangle is the safe zone. Guides are drawn only on the
contact sheet, never on the rendered video. The Gemini check packet asks for `VISUAL_QC`, and a
`FAIL` forces the verdict to `revise` with the reason prepended to the notes.

## 5. Validation

```bash
python -m compileall editor backend/app scripts
(cd editor/remotion && npx tsc --noEmit)
(cd frontend && npx tsc --noEmit && npm run build)
```
