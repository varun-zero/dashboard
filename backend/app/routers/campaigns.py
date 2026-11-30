from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Campaign, Channel
from app.schemas import (
    ActionOut,
    CampaignCreate,
    CampaignOut,
    CampaignUpdate,
    GeoCheckOut,
    TrackViewsIn,
)
from app.services.youtube_stats import TIER_1_COUNTRIES

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])

_COUNTRY_ALIASES = {"UK": "GB"}


def _canonical_country(code: str) -> str:
    upper = (code or "").strip().upper()
    return _COUNTRY_ALIASES.get(upper, upper)


def _get_campaign(db: Session, campaign_id: int) -> Campaign:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return campaign


def _get_channel(db: Session, channel_id: int) -> Channel:
    channel = db.get(Channel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


def _estimate(campaign: Campaign) -> float:
    gross = (campaign.tracked_views / 1000.0) * campaign.cpm_rate_usd
    return round(min(gross, campaign.per_clip_cap_usd), 2)


def _parse_geos(raw: str) -> set[str]:
    return {_canonical_country(part) for part in (raw or "").split(",") if part.strip()}


@router.get("", response_model=list[CampaignOut])
def list_campaigns(channel_id: int | None = None, db: Session = Depends(get_db)):
    query = select(Campaign)
    if channel_id is not None:
        query = query.where(Campaign.channel_id == channel_id)
    return db.scalars(query.order_by(Campaign.id.desc())).all()


@router.post("", response_model=CampaignOut, status_code=201)
def create_campaign(payload: CampaignCreate, db: Session = Depends(get_db)):
    _get_channel(db, payload.channel_id)
    campaign = Campaign(**payload.model_dump())
    campaign.estimated_earnings_usd = _estimate(campaign)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: int, db: Session = Depends(get_db)):
    return _get_campaign(db, campaign_id)


@router.patch("/{campaign_id}", response_model=CampaignOut)
def update_campaign(campaign_id: int, payload: CampaignUpdate, db: Session = Depends(get_db)):
    campaign = _get_campaign(db, campaign_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(campaign, key, value)
    campaign.estimated_earnings_usd = _estimate(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.delete("/{campaign_id}", response_model=ActionOut)
def delete_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = _get_campaign(db, campaign_id)
    db.delete(campaign)
    db.commit()
    return ActionOut(message="Campaign deleted.")


@router.post("/{campaign_id}/track", response_model=CampaignOut)
def track_views(campaign_id: int, payload: TrackViewsIn, db: Session = Depends(get_db)):
    campaign = _get_campaign(db, campaign_id)
    campaign.tracked_views = payload.tracked_views
    campaign.estimated_earnings_usd = _estimate(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("/{campaign_id}/geo-eligibility", response_model=GeoCheckOut)
def geo_eligibility(campaign_id: int, country: str, db: Session = Depends(get_db)):
    campaign = _get_campaign(db, campaign_id)
    raw_code = country.strip().upper()
    canonical = _canonical_country(raw_code)
    return GeoCheckOut(
        country=raw_code,
        eligible=canonical in _parse_geos(campaign.eligible_geos),
        eligible_geos=campaign.eligible_geos,
        tier1=canonical in TIER_1_COUNTRIES,
    )


@router.post("/{campaign_id}/recalculate", response_model=CampaignOut)
def recalculate(campaign_id: int, db: Session = Depends(get_db)):
    campaign = _get_campaign(db, campaign_id)
    if campaign.tracked_views < campaign.min_views_threshold:
        campaign.estimated_earnings_usd = 0.0
    else:
        campaign.estimated_earnings_usd = _estimate(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign
