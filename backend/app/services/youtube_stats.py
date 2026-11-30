from datetime import date, timedelta
from app.services.youtube_auth import get_youtube_client, get_analytics_client

TIER_1_COUNTRIES = {"US", "GB", "CA", "AU", "DE", "NL", "SE", "NO", "CH", "NZ"}

def sync_channel_identity(slug: str) -> dict:
    yt = get_youtube_client(slug)
    resp = yt.channels().list(part="snippet,statistics", mine=True).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError("No YouTube channel found for authorized account.")
    ch = items[0]
    return {
        "youtube_channel_id": ch["id"],
        "title": ch["snippet"]["title"],
        "subscribers": int(ch["statistics"].get("subscriberCount", 0)),
        "total_views": int(ch["statistics"].get("viewCount", 0)),
    }

def fetch_recent_analytics(slug: str, days: int = 14) -> dict:
    analytics = get_analytics_client(slug)
    end_d = date.today()
    start_d = end_d - timedelta(days=days)

    daily_resp = analytics.reports().query(
        ids="channel==MINE",
        startDate=start_d.isoformat(),
        endDate=end_d.isoformat(),
        metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
        dimensions="day",
        sort="day",
    ).execute()

    geo_resp = analytics.reports().query(
        ids="channel==MINE",
        startDate=start_d.isoformat(),
        endDate=end_d.isoformat(),
        metrics="views",
        dimensions="country",
        sort="-views",
        maxResults=25,
    ).execute()

    geo_rows = geo_resp.get("rows", [])
    total_geo_views = sum(r[1] for r in geo_rows) or 1
    tier1_views = sum(r[1] for r in geo_rows if r[0] in TIER_1_COUNTRIES)
    tier1_share = round((tier1_views / total_geo_views) * 100.0, 2)

    return {
        "daily_rows": daily_resp.get("rows", []),
        "tier1_geo_share_pct": tier1_share,
    }


def fetch_video_metrics(slug: str, video_ids: list[str], days: int = 90) -> dict[str, dict]:
    """Fetch per-video views/likes/shares/APV for published Shorts (1 Data unit + 1 Analytics query)."""
    clean_ids = [vid.strip() for vid in video_ids if vid and vid.strip()]
    if not clean_ids:
        return {}

    metrics: dict[str, dict] = {}
    yt = get_youtube_client(slug)
    for start in range(0, len(clean_ids), 50):
        batch = clean_ids[start : start + 50]
        resp = yt.videos().list(part="statistics", id=",".join(batch)).execute()
        for item in resp.get("items", []):
            vid = item.get("id")
            if not vid:
                continue
            stats = item.get("statistics") or {}
            metrics[vid] = {
                "views": int(stats.get("viewCount") or 0),
                "likes": int(stats.get("likeCount") or 0),
                "shares": 0,
                "apv_pct": 0.0,
            }

    try:
        analytics = get_analytics_client(slug)
        end_d = date.today()
        start_d = end_d - timedelta(days=days)
        for start in range(0, len(clean_ids), 50):
            batch = clean_ids[start : start + 50]
            rep = analytics.reports().query(
                ids="channel==MINE",
                startDate=start_d.isoformat(),
                endDate=end_d.isoformat(),
                metrics="views,averageViewPercentage,shares,likes",
                dimensions="video",
                filters=f"video=={','.join(batch)}",
                maxResults=len(batch),
            ).execute()
            for row in rep.get("rows", []):
                if len(row) < 5:
                    continue
                vid = str(row[0])
                entry = metrics.setdefault(
                    vid, {"views": 0, "likes": 0, "shares": 0, "apv_pct": 0.0}
                )
                entry["views"] = max(entry["views"], int(row[1] or 0))
                entry["apv_pct"] = float(row[2] or 0.0)
                entry["shares"] = int(row[3] or 0)
                entry["likes"] = max(entry["likes"], int(row[4] or 0))
    except Exception:
        # Analytics v2 per-video report can lag 24-48h; Data API view/like counts still apply.
        pass

    return metrics

