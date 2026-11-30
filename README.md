# YT Shorts Command Center

A **local-first** multi-channel control room for YouTube Shorts growth: zero-quota outlier research, a Gemini review bridge, slot scheduling, and real YouTube uploads. Every number in the UI comes from the FastAPI backend and the local SQLite database — no mock metrics.

```
yt-command-center/
├── backend/     FastAPI + SQLAlchemy 2.0 + SQLite (WAL) + APScheduler
├── frontend/    Next.js App Router + TypeScript + Tailwind + Lucide
├── credentials/ client_secrets.json + token_<slug>.json  (git-ignored)
├── storage/
│   ├── raw_leads/    reference subtitles pulled during URL inspection
│   ├── ready_edits/  your finished 9:16 MP4s (streamed at /media)
│   └── archive/      moved here automatically after a successful upload
└── scripts/     CLI OAuth fallback
```

## 1. Prerequisites

* Python **3.11+** (3.13 works)
* Node.js **20+**
* **ffmpeg / ffprobe on PATH** (`ffprobe -version` must work). Used for Shorts eligibility checks and local previews.
* A Google Cloud project with the **YouTube Data API v3** and **YouTube Analytics API** enabled, plus an **OAuth 2.0 Client ID (Desktop app)**.

### Windows PowerShell (ffmpeg via winget)

```powershell
winget install --id Gyan.FFmpeg -E
ffprobe -version
```

### Linux / WSL

```bash
sudo apt update && sudo apt install -y ffmpeg
ffprobe -version
```

## 2. Install & run the backend

### Windows PowerShell

```powershell
cd C:\Users\varun\Projects\yt-command-center\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # optional
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

If PowerShell blocks activation: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

### Linux / WSL

```bash
cd yt-command-center/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # optional
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: <http://localhost:8000/docs> · health: <http://localhost:8000/api/health>

The database (`yt_command_center.db`) and all folders are created automatically on first launch.

## 3. Install & run the frontend

### Windows PowerShell

```powershell
cd C:\Users\varun\Projects\yt-command-center\frontend
npm install
npm run dev
```

### Linux / WSL

```bash
cd yt-command-center/frontend
npm install
npm run dev
```

Open <http://localhost:3000>. Set `NEXT_PUBLIC_API_URL` in a `frontend/.env.local` if the backend is not on `http://localhost:8000`.

## 4. Connect a channel

1. Create an OAuth 2.0 Client ID of type **Web application** (this is the type the dashboard callback needs) and save its JSON as `credentials/client_secrets.json`. Enable **YouTube Data API v3** and **YouTube Analytics API** on the same Google Cloud project.
2. Add your Gmail address under **OAuth consent screen → Test users** for every channel account you will connect, otherwise Google returns `access_denied`.
3. In **Channels**, add a niche channel, set its slot times + timezone, and write its Gemini rulebook.
4. Click **Connect YouTube Account (OAuth)**. Google redirects back to
   `http://localhost:8000/api/channels/oauth/callback`; the token is stored as
   `credentials/token_<slug>.json` and the UI shows a live emerald **Connected** badge.
5. Register that exact redirect URI in Google Cloud Console → OAuth client → *Authorized redirect URIs*.

> **Testing-mode token expiry:** while the OAuth consent screen stays in **Testing**, Google
> expires refresh tokens every 7 days. Either re-authenticate each channel weekly in `/channels`,
> or publish the app (click *Advanced → Go to app* once per channel) to stop the weekly expiry.

**Web application vs Desktop app client — important:** the dashboard callback flow requires a
**Web application** OAuth client (`client_secrets.json` contains a `"web"` key). The CLI fallback
below uses `InstalledAppFlow`, which only accepts a **Desktop app** client (`"installed"` key).
Running it with a Web client now exits with a clean message pointing you back to `/channels`
instead of crashing inside google-auth-oauthlib. You do not need a second client just for the UI.

CLI fallback — only for a separate **Desktop app** OAuth client (opens a local browser loopback flow):

```powershell
# from the repo root, with the backend venv active
python scripts\authorize_channel.py my-channel-slug
```

```bash
python scripts/authorize_channel.py my-channel-slug
```

## 5. Workflow

1. **Research** → scan a niche query (yt-dlp, **0 API units**) or paste one reference URL. Leads are ranked by `views / max(subscribers, 100)`.
2. Promote a validated lead → a draft appears in **Queue**.
3. **Queue** → attach a finished `.mp4` from `storage/ready_edits` (one click) or upload it through the UI. Preview it with the built-in 9:16 player, run `ffprobe`, then copy the Gemini check packet.
4. Paste Gemini's reply into the modal → score, verdict, optimized title and tags are parsed back into the queue item.
5. Choose a smart slot (8–12h apart for 2/day channels), then upload. Successful uploads move the edit to `storage/archive/`.
6. **Analytics** → sync Data + Analytics v2 metrics, and enter the two Studio-only fields (Returning Viewers, Stayed-to-Watch %) directly on each Channel Card.
7. **Campaigns** → set CPM, eligible geos, view threshold and per-clip cap; tracked views recalculate the capped earnings estimate.

## 6. Quota model

| Bucket | Meter | What increments it |
|---|---|---|
| Uploads | `Uploads X/100` | each `videos.insert` |
| Searches | `Searches X/100` | reserved for Data API `search.list` (yt-dlp research costs 0) |
| General | `General X/10000` | `channels.list` (+1), `reports.query` (+2 per sync), `thumbnails.set` (+50) |

Rows are keyed by **Pacific Time** date in `quota_usage_logs` and roll over automatically at 00:05 PT via APScheduler. A 403 `quotaExceeded` from YouTube is never retried.

Automatic publishing of due approved slots is **off by default**. Opt in with an OS environment variable before starting uvicorn:

```powershell
$env:AUTO_PUBLISH_ENABLED="true"
```

```bash
AUTO_PUBLISH_ENABLED=true uvicorn app.main:app --reload
```

## 7. API map

| Area | Endpoints |
|---|---|
| Channels | `GET/POST /api/channels`, `GET/PATCH/DELETE /api/channels/{id}`, `/oauth/start`, `/oauth/callback`, `/{id}/disconnect`, `/{id}/sync-identity`, `/credentials/status` |
| Research | `GET /api/research/leads`, `POST /scan`, `POST /inspect`, `PATCH/DELETE /leads/{id}`, `POST /leads/{id}/promote`, `GET /raw-assets` |
| Queue | `GET /api/queue/clips`, `GET /local-files`, `POST /attach`, `POST /upload-file`, `PATCH/DELETE /clips/{id}`, `POST /clips/{id}/probe`, `/gemini-packet`, `/gemini-verdict`, `/schedule`, `/upload` |
| Campaigns | `GET/POST /api/campaigns`, `GET/PATCH/DELETE /{id}`, `POST /{id}/track`, `POST /{id}/recalculate`, `GET /{id}/geo-eligibility` |
| Analytics | `GET /api/analytics/quota`, `/quota/history`, `/summary`, `/metrics`, `/today`, `POST /sync`, `/studio-entry`, `PATCH /metrics/{id}/studio` |
| Media | `GET /media/<file>.mp4` (static preview stream) |

## 8. Validation

```powershell
python -m compileall backend/app scripts
cd frontend && npx tsc --noEmit
```

```bash
python -m compileall backend/app scripts
cd frontend && npx tsc --noEmit
```
