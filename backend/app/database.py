from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={
        "check_same_thread": False,
        "timeout": 30,
    },
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA busy_timeout=30000;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA temp_store=MEMORY;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Additive, idempotent SQLite migrations for existing yt_command_center.db files.
OUTLIER_LEAD_ADDITIVE_COLUMNS: list[tuple[str, str]] = [
    ("video_id", "VARCHAR(32) NOT NULL DEFAULT ''"),
    ("upload_date", "VARCHAR(16) NOT NULL DEFAULT ''"),
    ("views_per_day", "FLOAT NOT NULL DEFAULT 0.0"),
    ("hashtags_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("source_mode", "VARCHAR(32) NOT NULL DEFAULT 'search'"),
    ("thumbnail_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
    ("is_short", "BOOLEAN NOT NULL DEFAULT 1"),
    ("width", "INTEGER NOT NULL DEFAULT 0"),
    ("height", "INTEGER NOT NULL DEFAULT 0"),
    ("clip_score", "FLOAT NOT NULL DEFAULT 0.0"),
    ("clip_score_reasons_json", "TEXT NOT NULL DEFAULT '[]'"),
]

CLIPS_QUEUE_ADDITIVE_COLUMNS: list[tuple[str, str]] = [
    ("postmortem_status", "VARCHAR(24) NOT NULL DEFAULT 'pending'"),
    ("times_normal", "FLOAT NOT NULL DEFAULT 0.0"),
    ("hook_shape", "VARCHAR(160) NOT NULL DEFAULT ''"),
    ("engine_used", "VARCHAR(24) NOT NULL DEFAULT ''"),
    ("parent_clip_id", "INTEGER"),
    ("clip_views", "INTEGER NOT NULL DEFAULT 0"),
    ("clip_apv_pct", "FLOAT NOT NULL DEFAULT 0.0"),
    ("clip_shares", "INTEGER NOT NULL DEFAULT 0"),
    ("clip_likes", "INTEGER NOT NULL DEFAULT 0"),
    ("clip_duration_sec", "FLOAT NOT NULL DEFAULT 0.0"),
]

SQLITE_INDEX_STATEMENTS: list[str] = [
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_video_id ON outlier_leads (video_id);",
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_channel_id ON outlier_leads (channel_id);",
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_status ON outlier_leads (status);",
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_views_per_day ON outlier_leads (views_per_day);",
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_clip_score ON outlier_leads (clip_score DESC);",
    "CREATE INDEX IF NOT EXISTS ix_outlier_leads_channel_status ON outlier_leads (channel_id, status);",
    "CREATE INDEX IF NOT EXISTS ix_clips_queue_channel_status ON clips_queue (channel_id, status);",
    "CREATE INDEX IF NOT EXISTS ix_clips_queue_channel_postmortem ON clips_queue (channel_id, postmortem_status);",
    "CREATE INDEX IF NOT EXISTS ix_daily_metrics_channel_date ON daily_metrics (channel_id, date);",
    "CREATE INDEX IF NOT EXISTS ix_hook_bank_channel_ratio ON hook_bank (channel_id, outlier_ratio DESC);",
    "CREATE INDEX IF NOT EXISTS ix_hook_bank_channel_shape ON hook_bank (channel_id, hook_shape);",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_content_map_channel_topic_norm ON content_map (channel_id, lower(trim(topic)));",
    "CREATE INDEX IF NOT EXISTS ix_content_map_channel_status ON content_map (channel_id, status);",
    "CREATE INDEX IF NOT EXISTS ix_channel_lessons_channel_status_created ON channel_lessons (channel_id, status, created_at DESC);",
]

_YT_ID_PATTERNS = (
    re.compile(r"/shorts/([A-Za-z0-9_-]{11})"),
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/embed/([A-Za-z0-9_-]{11})"),
)


def _extract_yt_id_from_url(url: str | None) -> str:
    if not url:
        return ""
    for pat in _YT_ID_PATTERNS:
        m = pat.search(url)
        if m:
            return m.group(1)
    return ""


def _ensure_additive_columns(conn, table_name: str, columns: list[tuple[str, str]]) -> int:
    existing_cols = {
        row[1]
        for row in conn.execute(text(f"PRAGMA table_info({table_name});")).fetchall()
    }
    added = 0
    for col_name, col_ddl in columns:
        if col_name not in existing_cols:
            conn.execute(
                text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl};")
            )
            added += 1
    return added


def run_migrations(bind_engine=None) -> dict[str, int]:
    """Safely ensure tables, additive columns, backfilled video_ids, and indexes exist.

    Strictly additive and idempotent: never drops or modifies existing channels,
    OAuth token references, queue items, or campaigns.
    """
    target_engine = bind_engine or engine
    # Ensure ORM models are registered before create_all.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine)

    added_columns = 0
    backfilled_ids = 0
    with target_engine.begin() as conn:
        added_columns += _ensure_additive_columns(
            conn, "outlier_leads", OUTLIER_LEAD_ADDITIVE_COLUMNS
        )
        added_columns += _ensure_additive_columns(
            conn, "clips_queue", CLIPS_QUEUE_ADDITIVE_COLUMNS
        )

        # Backfill video_id on pre-existing outlier_leads rows where missing.
        rows = conn.execute(
            text(
                "SELECT id, source_url FROM outlier_leads "
                "WHERE video_id IS NULL OR video_id = '';"
            )
        ).fetchall()
        for row_id, source_url in rows:
            vid = _extract_yt_id_from_url(source_url)
            if vid:
                conn.execute(
                    text("UPDATE outlier_leads SET video_id = :vid WHERE id = :id;"),
                    {"vid": vid, "id": row_id},
                )
                backfilled_ids += 1

        for stmt in SQLITE_INDEX_STATEMENTS:
            conn.execute(text(stmt))

    return {
        "added_columns": added_columns,
        "backfilled_video_ids": backfilled_ids,
        "indexes_ensured": len(SQLITE_INDEX_STATEMENTS),
    }


PACIFIC_TZ = ZoneInfo("America/Los_Angeles")


def pacific_today() -> str:
    """Current YouTube quota day (midnight Pacific Time)."""
    return datetime.now(PACIFIC_TZ).strftime("%Y-%m-%d")


def get_quota_row(db, date_pt: str | None = None):
    """Return today's quota row, creating a zeroed row on first access."""
    from app.models import QuotaUsageLog  # lazy import avoids a model/database cycle

    date_pt = date_pt or pacific_today()
    row = db.execute(
        select(QuotaUsageLog).where(QuotaUsageLog.date_pt == date_pt)
    ).scalar_one_or_none()
    if row is None:
        row = QuotaUsageLog(date_pt=date_pt)
        db.add(row)
        try:
            db.commit()
            db.refresh(row)
        except IntegrityError:
            db.rollback()
            row = db.execute(
                select(QuotaUsageLog).where(QuotaUsageLog.date_pt == date_pt)
            ).scalar_one()
    return row


def record_quota_usage(
    db,
    *,
    uploads: int = 0,
    searches: int = 0,
    general: int = 0,
):
    """Atomically increment one or more daily quota buckets for the PT day."""
    row = get_quota_row(db)
    row.uploads_used += uploads
    row.searches_used += searches
    row.general_units_used += general
    db.commit()
    db.refresh(row)
    return row
