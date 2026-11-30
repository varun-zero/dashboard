from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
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
        db.commit()
        db.refresh(row)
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
