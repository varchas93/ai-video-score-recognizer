from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    ConfidenceTier,
    ExtractedFrame,
    Player,
    PlayerStatistic,
    Team,
    VideoSource,
    VideoStatus,
)
from app.schemas import DashboardSummary

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummary:
    total_videos = db.query(func.count(VideoSource.id)).scalar() or 0
    status_rows = (
        db.query(VideoSource.status, func.count(VideoSource.id))
        .group_by(VideoSource.status)
        .all()
    )
    status_counts = {status: count for status, count in status_rows}

    total_players = db.query(func.count(Player.id)).scalar() or 0
    total_teams = db.query(func.count(Team.id)).scalar() or 0
    total_stats = db.query(func.count(PlayerStatistic.id)).scalar() or 0
    total_scoreboard_frames = (
        db.query(func.count(ExtractedFrame.id))
        .filter(ExtractedFrame.is_scoreboard.is_(True))
        .scalar()
        or 0
    )

    tier_rows = (
        db.query(PlayerStatistic.confidence_tier, func.count(PlayerStatistic.id))
        .group_by(PlayerStatistic.confidence_tier)
        .all()
    )
    confidence_breakdown = {tier.value: 0 for tier in ConfidenceTier}
    for tier, count in tier_rows:
        confidence_breakdown[tier] = count

    return DashboardSummary(
        total_videos=total_videos,
        processing_videos=status_counts.get(VideoStatus.PROCESSING.value, 0),
        completed_videos=status_counts.get(VideoStatus.COMPLETED.value, 0),
        failed_videos=status_counts.get(VideoStatus.FAILED.value, 0),
        paused_videos=status_counts.get(VideoStatus.PAUSED.value, 0),
        pending_videos=status_counts.get(VideoStatus.PENDING.value, 0),
        total_players_recognised=total_players,
        total_teams_recognised=total_teams,
        total_statistics_extracted=total_stats,
        total_scoreboard_frames=total_scoreboard_frames,
        confidence_breakdown=confidence_breakdown,
    )
