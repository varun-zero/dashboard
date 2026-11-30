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
