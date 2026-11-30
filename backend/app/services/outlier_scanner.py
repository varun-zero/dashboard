"""Backwards-compatible wrapper around app.services.research."""
from __future__ import annotations

from app.schemas import ScanRequest
from app.services.research import run_discovery_pipeline


def scan_youtube_shorts_outliers(
    query: str,
    max_results: int = 15,
    min_ratio: float = 2.0,
    *,
    min_views: int = 50000,
    max_age_days: int | None = 30,
    shorts_only: bool = True,
) -> list[dict]:
    payload = ScanRequest(
        channel_id=0,
        source_mode="search",
        query=query,
        max_results=max_results,
        min_ratio=min_ratio,
        min_views=min_views,
        upload_window="custom" if max_age_days is not None else "any",
        max_age_days=max_age_days,
        shorts_only=shorts_only,
        duration_band="any_short",
    )
    _label, ranked, _rejected, _checked = run_discovery_pipeline(payload)
    return ranked
