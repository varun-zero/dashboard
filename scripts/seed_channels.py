"""Idempotently upsert the starter channels by slug.

    python scripts/seed_channels.py

Safe to re-run: existing rows are updated in place, never deleted.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal, engine  # noqa: E402
from app.models import Base, Channel  # noqa: E402

CASTCUTS_RULEBOOK = """CHANNEL IDENTITY: CastCutsFM — creator podcasts, Twitch/Kick streamer highlights, viral interviews, and high-stakes debates.
TARGET DEMOGRAPHIC: Global English Tier-1 viewers (US, UK, CA, AU). Stick to sharp storytelling, contrarian takes, or comedic tension; avoid inside jokes requiring long stream context.
DURATION & PACING: Optimal length 28-52 seconds. Cut dead air, filler words ("um", "like"), and slow setups over 0.35s so the conversation moves briskly.
HOOK MECHANIC (0-2s): Start mid-tension or on the sharpest claim, paired with a bold 4-7 word hook card framing the stake.
EDITING & FRAMING: Use face_track for single-speaker closeups or blurred_backdrop / split_screen for two-person podcast angles. Kinetic word-highlighted captions normalized to -14 LUFS.
VISUAL QC & SAFE ZONES: Keep speaker faces centered and hook banner + captions strictly inside the amber safe-zone box (clearing top 15%, bottom 35%, right 18%). Zero Twitch/Kick/TikTok watermarks or duplicate pre-baked captions.
AUTOMATIC HARD FAILS: Slow 5-second intro buildup, third-party watermarks, double-stacked subtitles, blurry upscale, or captions touching red danger zones."""

BYTECUTS_RULEBOOK = """CHANNEL IDENTITY: ByteCutsFM — AI tools, tech launches, SaaS/app breakdowns, and builder psychology for high-CPM global viewers.
TARGET DEMOGRAPHIC: Global English Tier-1 (US, UK, CA, EU, AU). High advertiser value; avoid shallow engagement bait.
DURATION & PACING: Optimal length 30-55 seconds. Introduce a visual state change every 2-4 seconds (zoom push-in, UI callout, metric card, or cut) to hold >65% stayed-to-watch retention.
HOOK MECHANIC (0-2s): Lead with a concrete benchmark, dollar figure, contrarian claim, or specific before/after result. Ban generic intros like "In today's video" or "AI is crazy".
EDITING & FRAMING: Prefer HyperFrames for data cards/explainers/UI callouts and Remotion for talking-head breakdowns. Use blurred_backdrop or split_screen for 16:9 software demos so UI text stays legible. Strip pauses over 0.35s.
VISUAL QC & SAFE ZONES: Zero illegible tiny screenshots. Hook banner and captions strictly inside the amber safe-zone box (clearing top 15%, bottom 35%, right 18%). Zero source creator handles or screen-recorder watermarks.
AUTOMATIC HARD FAILS: Fabricated stats/benchmarks, illegible micro-text UI, safe-zone overlap, source watermarks, or robotic pacing with dead air."""

SEED = [
    {
        "name": "CastCutsFM",
        "slug": "castcutsfm",
        "niche_category": "Podcasts & Streamers",
        "target_daily_uploads": 1,
        "slot_1_time": "09:00",
        "slot_2_time": "20:00",
        "timezone": "America/New_York",
        "gemini_rulebook": CASTCUTS_RULEBOOK,
    },
    {
        "name": "ByteCutsFM",
        "slug": "bytecutsfm",
        "niche_category": "Tech, AI & Business",
        "target_daily_uploads": 1,
        "slot_1_time": "09:00",
        "slot_2_time": "20:00",
        "timezone": "America/New_York",
        "gemini_rulebook": BYTECUTS_RULEBOOK,
    },
]


def main() -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for values in SEED:
            channel = db.query(Channel).filter(Channel.slug == values["slug"]).one_or_none()
            if channel is None:
                channel = Channel(**values)
                db.add(channel)
                action = "created"
            else:
                for key, value in values.items():
                    setattr(channel, key, value)
                action = "updated"
            db.commit()
            db.refresh(channel)
            print(f"[{action}] #{channel.id} {channel.slug} ({channel.name}) authenticated={channel.is_authenticated}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
