from difflib import SequenceMatcher
from sqlalchemy.orm import Session

from app.models import Player, PlayerStatistic, Team, Tournament


def get_or_create_tournament(db: Session, name: str | None, game: str = "BGMI/PUBG") -> Tournament | None:
    if not name:
        return None
    clean = name.strip()
    if not clean:
        return None
    existing = db.query(Tournament).filter(Tournament.name.ilike(clean)).first()
    if existing:
        return existing
    t = Tournament(name=clean, game=game)
    db.add(t)
    db.flush()
    return t


def get_or_create_team(db: Session, team_name: str | None, tournament_id: int | None = None) -> Team | None:
    if not team_name:
        return None
    clean = team_name.strip()
    if not clean:
        return None
    existing = db.query(Team).filter(Team.name.ilike(clean)).first()
    if existing:
        return existing
    team = Team(name=clean, short_tag=clean[:8].upper(), tournament_id=tournament_id)
    db.add(team)
    db.flush()
    return team


def resolve_player_without_automerging(
    db: Session,
    raw_player_name: str,
    team_id: int | None,
) -> tuple[Player, str | None]:
    """
    Organize recognized players while strictly obeying Section 3.5:
    'The initial system should not assume that two similar player names are necessarily the same person.'
    - Exact case-insensitive match -> reuse same Player record.
    - Similar spelling (ratio >= 0.80) -> create distinct Player record AND return variant candidate for review.
    """
    clean = raw_player_name.strip()
    exact = db.query(Player).filter(Player.canonical_name.ilike(clean)).first()
    if exact:
        if team_id and exact.team_id is None:
            exact.team_id = team_id
        aliases = list(exact.raw_aliases or [])
        if clean not in aliases:
            aliases.append(clean)
            exact.raw_aliases = aliases
        return exact, None

    variant_candidate: str | None = None
    best_ratio = 0.0
    all_players = db.query(Player).all()
    for p in all_players:
        ratio = SequenceMatcher(None, clean.lower(), p.canonical_name.lower()).ratio()
        if 0.78 <= ratio < 1.0 and ratio > best_ratio:
            best_ratio = ratio
            variant_candidate = p.canonical_name

    player = Player(canonical_name=clean, team_id=team_id, raw_aliases=[clean])
    db.add(player)
    db.flush()
    return player, variant_candidate


def is_duplicate_stat_observation(
    db: Session,
    video_source_id: int,
    player_name: str,
    team_name: str | None,
    kills: int | None,
    damage: int | None,
    placement: int | None,
) -> bool:
    """Detect if the exact same player stat snapshot was already recorded for this video."""
    recent = (
        db.query(PlayerStatistic)
        .filter(
            PlayerStatistic.video_source_id == video_source_id,
            PlayerStatistic.player_name.ilike(player_name.strip()),
        )
        .order_by(PlayerStatistic.timestamp_sec.desc())
        .first()
    )
    if not recent:
        return False

    same_team = (recent.team_name or "").lower() == (team_name or "").lower()
    return (
        same_team
        and recent.kills == kills
        and recent.damage == damage
        and recent.placement == placement
    )
