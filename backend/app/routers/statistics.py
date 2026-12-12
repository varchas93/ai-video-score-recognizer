import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Player, PlayerStatistic, RecognitionHistory, Team
from app.pipeline.entity_matcher import get_or_create_team
from app.schemas import (
    PlayerStatisticCorrection,
    PlayerStatisticOut,
    RecognitionHistoryOut,
)

router = APIRouter(prefix="/api", tags=["statistics"])


def _apply_stat_filters(
    query,
    video_source_id: int | None,
    match_number: int | None,
    team_name: str | None,
    player_search: str | None,
    confidence_tier: str | None,
    exclude_duplicates: bool,
):
    if video_source_id is not None:
        query = query.filter(PlayerStatistic.video_source_id == video_source_id)
    if match_number is not None:
        query = query.filter(PlayerStatistic.match_number == match_number)
    if team_name:
        query = query.filter(PlayerStatistic.team_name.ilike(f"%{team_name.strip()}%"))
    if player_search:
        term = f"%{player_search.strip()}%"
        query = query.filter(
            (PlayerStatistic.player_name.ilike(term))
            | (PlayerStatistic.raw_player_name.ilike(term))
            | (PlayerStatistic.team_name.ilike(term))
        )
    if confidence_tier:
        query = query.filter(PlayerStatistic.confidence_tier == confidence_tier)
    if exclude_duplicates:
        query = query.filter(PlayerStatistic.is_duplicate_observation.is_(False))
    return query


@router.get("/statistics", response_model=list[PlayerStatisticOut])
def list_statistics(
    video_source_id: int | None = Query(default=None),
    match_number: int | None = Query(default=None),
    team_name: str | None = Query(default=None),
    player_search: str | None = Query(default=None),
    confidence_tier: str | None = Query(default=None),
    exclude_duplicates: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[PlayerStatistic]:
    query = _apply_stat_filters(
        db.query(PlayerStatistic),
        video_source_id,
        match_number,
        team_name,
        player_search,
        confidence_tier,
        exclude_duplicates,
    )
    return query.order_by(PlayerStatistic.timestamp_sec.desc(), PlayerStatistic.id.desc()).limit(500).all()


@router.get("/statistics/consolidated", response_model=list[PlayerStatisticOut])
def consolidated_statistics(
    video_source_id: int | None = Query(default=None),
    match_number: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PlayerStatistic]:
    """
    Return the latest observation per (video_source_id, player_name) for consolidated standings,
    without deleting or overwriting historical observations.
    """
    query = _apply_stat_filters(
        db.query(PlayerStatistic),
        video_source_id,
        match_number,
        None,
        None,
        None,
        True,
    )
    rows = query.order_by(PlayerStatistic.timestamp_sec.desc(), PlayerStatistic.id.desc()).all()
    seen: set[tuple[int, str]] = set()
    latest: list[PlayerStatistic] = []
    for row in rows:
        key = (row.video_source_id, row.player_name.lower())
        if key not in seen:
            seen.add(key)
            latest.append(row)
    latest.sort(key=lambda r: (r.placement if r.placement is not None else 999, -(r.kills or 0)))
    return latest


@router.patch("/statistics/{stat_id}", response_model=PlayerStatisticOut)
def correct_statistic(
    stat_id: int,
    payload: PlayerStatisticCorrection,
    db: Session = Depends(get_db),
) -> PlayerStatistic:
    """
    Manual correction preserving original raw_player_name, raw_team_name, and raw_ocr_payload.
    Appends an audit record to recognition_history.
    """
    stat = db.get(PlayerStatistic, stat_id)
    if not stat:
        raise HTTPException(status_code=404, detail="Statistic record not found")

    prev_vals = {
        "player_name": stat.player_name,
        "team_name": stat.team_name,
        "kills": stat.kills,
        "damage": stat.damage,
        "assists": stat.assists,
        "placement": stat.placement,
        "survival_time": stat.survival_time,
        "match_number": stat.match_number,
    }

    updates = payload.model_dump(exclude_unset=True, exclude={"note"})
    new_vals = dict(prev_vals)
    for k, v in updates.items():
        setattr(stat, k, v)
        new_vals[k] = v

    if "team_name" in updates and updates["team_name"]:
        team = get_or_create_team(db, updates["team_name"])
        stat.team_id = team.id if team else stat.team_id

    stat.is_corrected = True
    hist = RecognitionHistory(
        statistic_id=stat.id,
        action="manual_correction",
        previous_values=prev_vals,
        new_values=new_vals,
        actor="user",
        note=payload.note or "Manual correction via dashboard",
    )
    db.add(hist)
    db.commit()
    db.refresh(stat)
    return stat


@router.get("/statistics/export")
def export_statistics(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    video_source_id: int | None = Query(default=None),
    match_number: int | None = Query(default=None),
    team_name: str | None = Query(default=None),
    player_search: str | None = Query(default=None),
    confidence_tier: str | None = Query(default=None),
    exclude_duplicates: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    query = _apply_stat_filters(
        db.query(PlayerStatistic),
        video_source_id,
        match_number,
        team_name,
        player_search,
        confidence_tier,
        exclude_duplicates,
    )
    rows = query.order_by(PlayerStatistic.video_source_id.asc(), PlayerStatistic.timestamp_sec.asc()).all()

    headers = [
        "ID",
        "Video ID",
        "Match Number",
        "Tournament",
        "Timestamp (s)",
        "Team",
        "Raw OCR Team",
        "Player",
        "Raw OCR Player",
        "Kills",
        "Damage",
        "Assists",
        "Placement",
        "Survival Time",
        "Confidence (%)",
        "Confidence Tier",
        "Corrected",
        "Duplicate Observation",
    ]

    data_rows = [
        [
            r.id,
            r.video_source_id,
            r.match_number,
            r.tournament_name or "",
            r.timestamp_sec,
            r.team_name or "",
            r.raw_team_name or "",
            r.player_name,
            r.raw_player_name,
            r.kills,
            r.damage,
            r.assists,
            r.placement,
            r.survival_time or "",
            round(r.confidence_score * 100, 1),
            r.confidence_tier,
            "Yes" if r.is_corrected else "No",
            "Yes" if r.is_duplicate_observation else "No",
        ]
        for r in rows
    ]

    if format == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Player Statistics"
        ws.append(headers)
        for dr in data_rows:
            ws.append(dr)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="esports_statistics.xlsx"'},
        )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(data_rows)
    csv_bytes = io.BytesIO(csv_buf.getvalue().encode("utf-8-sig"))
    return StreamingResponse(
        csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="esports_statistics.csv"'},
    )


@router.get("/players")
def list_players(db: Session = Depends(get_db)) -> list[dict]:
    players = db.query(Player).order_by(Player.canonical_name.asc()).all()
    teams_map = {t.id: t.name for t in db.query(Team).all()}
    return [
        {
            "id": p.id,
            "canonical_name": p.canonical_name,
            "team_id": p.team_id,
            "team_name": teams_map.get(p.team_id) if p.team_id else None,
            "raw_aliases": p.raw_aliases or [],
            "created_at": p.created_at,
        }
        for p in players
    ]


@router.get("/teams")
def list_teams(db: Session = Depends(get_db)) -> list[dict]:
    teams = db.query(Team).order_by(Team.name.asc()).all()
    return [
        {"id": t.id, "name": t.name, "short_tag": t.short_tag, "created_at": t.created_at}
        for t in teams
    ]


@router.get("/history", response_model=list[RecognitionHistoryOut])
def list_recognition_history(
    statistic_id: int | None = Query(default=None),
    action: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RecognitionHistory]:
    query = db.query(RecognitionHistory)
    if statistic_id is not None:
        query = query.filter(RecognitionHistory.statistic_id == statistic_id)
    if action:
        query = query.filter(RecognitionHistory.action == action)
    return query.order_by(RecognitionHistory.created_at.desc()).limit(300).all()
