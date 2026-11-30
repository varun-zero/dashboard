from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401 - registers ORM metadata
from app.config import ROOT_DIR, settings
from app.database import SessionLocal, get_quota_row, run_migrations
from app.routers import analytics, campaigns, channels, memory, queue, research
from app.routers.queue import publish_due_scheduled_clips
from app.services import youtube_auth
from app.services.rust_bridge import get_rust_backend_mode, is_rust_core_available


def _ensure_daily_quota_row() -> None:
    db = SessionLocal()
    try:
        get_quota_row(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations()
    youtube_auth.prune_expired_oauth_states()
    _ensure_daily_quota_row()

    scheduler = BackgroundScheduler(timezone=ZoneInfo("America/Los_Angeles"))
    scheduler.add_job(
        _ensure_daily_quota_row,
        trigger=CronTrigger(hour=0, minute=5, timezone=ZoneInfo("America/Los_Angeles")),
        id="quota-rollover",
        replace_existing=True,
    )
    scheduler.add_job(
        publish_due_scheduled_clips,
        trigger=IntervalTrigger(minutes=10),
        id="publish-due-clips",
        replace_existing=True,
    )
    scheduler.start()
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.APP_NAME,
    description="Local-first YouTube Shorts growth, outlier research and upload command center.",
    version="1.1.0",
    lifespan=lifespan,
)

origins = {
    settings.FRONTEND_URL,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(channels.router)
app.include_router(research.router)
app.include_router(queue.router)
app.include_router(campaigns.router)
app.include_router(analytics.router)
app.include_router(memory.router)

# Local 9:16 edits are streamed straight from storage/ready_edits for visual QC.
app.mount(
    "/media",
    StaticFiles(directory=str(settings.STORAGE_READY_DIR)),
    name="media",
)


def _pulsecut_available() -> bool:
    """Non-blocking binary-existence check for the optional PulseCut engine."""
    vendored = ROOT_DIR / "editor" / "pulsecut_bridge" / "bin"
    if any(
        (vendored / name).is_file()
        for name in ("pulsecut-render.exe", "pulsecut-render", "pulsecut.exe", "pulsecut")
    ):
        return True

    configured = Path(settings.PULSECUT_ROOT)
    candidates = [
        configured,
        ROOT_DIR / configured,
        ROOT_DIR.parent / configured,
        ROOT_DIR.parent.parent / "pulsecut",
    ]
    for candidate in candidates:
        release = candidate.resolve() / "target" / "release"
        if any(
            (release / name).is_file()
            for name in ("pulsecut-render.exe", "pulsecut-render", "pulsecut.exe", "pulsecut")
        ):
            return True
    return False


@app.get("/api/health")
async def health():
    """Ultra-fast async health check (never waits on threadpool or SQLite locks)."""
    return {
        "ok": True,
        "app": settings.APP_NAME,
        "client_secrets_present": settings.CLIENT_SECRETS_FILE.exists(),
        "pulsecut_available": _pulsecut_available(),
        "rust_core_available": is_rust_core_available(),
        "rust_core_mode": get_rust_backend_mode(),
    }


@app.get("/")
async def root():
    return {"name": settings.APP_NAME, "docs": "/docs", "api": "/api"}
