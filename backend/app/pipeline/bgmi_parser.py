from dataclasses import dataclass, field
import re
import statistics

from app.config import settings
from app.models import ConfidenceTier
from app.pipeline.ocr_engine import OCRBlock


HEADER_SYNONYMS: dict[str, tuple[str, ...]] = {
    "placement": ("RANK", "#", "POS", "PLACE", "PLACEMENT"),
    "team": ("TEAM", "CLAN", "SQUAD", "ORG"),
    "player": ("PLAYER", "NAME", "IGN", "PLAYERS"),
    "kills": ("KILLS", "KILL", "ELIMS", "ELIM", "FINISHES", "FIN"),
    "damage": ("DAMAGE", "DMG"),
    "assists": ("ASSISTS", "ASSIST", "AST"),
    "survival_time": ("SURVIVAL", "TIME", "SURV"),
    "points": ("PTS", "POINTS", "TOTAL"),
}

STOP_WORDS = {
    "TOTAL",
    "STANDINGS",
    "LEADERBOARD",
    "MATCH",
    "WWCD",
    "TOURNAMENT",
    "OVERALL",
    "SCOREBOARD",
    "TOP FRAGGERS",
    "PLAYER STATISTICS",
    "BGMI",
    "PUBG",
}


@dataclass
class ParsedPlayerRow:
    raw_player_name: str
    raw_team_name: str | None
    kills: int | None
    damage: int | None
    assists: int | None
    placement: int | None
    survival_time: str | None
    confidence_score: float
    confidence_tier: str
    field_confidences: dict[str, float]
    raw_row_blocks: list[dict] = field(default_factory=list)


@dataclass
class ParsedScoreboard:
    tournament_name: str | None
    match_number: int | None
    rows: list[ParsedPlayerRow]


def classify_confidence(score: float) -> str:
    if score >= settings.confidence_high:
        return ConfidenceTier.HIGH.value
    if score >= settings.confidence_medium:
        return ConfidenceTier.MEDIUM.value
    if score >= settings.confidence_low:
        return ConfidenceTier.LOW.value
    return ConfidenceTier.UNREADABLE.value


def _parse_int(text: str) -> int | None:
    cleaned = text.replace(",", "").replace(" ", "").strip()
    cleaned = re.sub(r"^[#Nn][Oo]?\.?", "", cleaned)
    m = re.fullmatch(r"(\d{1,5})(?:st|nd|rd|th)?", cleaned, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def _parse_survival_time(text: str) -> str | None:
    m = re.search(r"\b(\d{1,2}:\d{2}(?::\d{2})?)\b", text.strip())
    return m.group(1) if m else None


def _group_blocks_into_rows(blocks: list[OCRBlock]) -> list[list[OCRBlock]]:
    if not blocks:
        return []
    heights = [b.height for b in blocks if b.height > 2]
    median_h = statistics.median(heights) if heights else 20.0
    y_tol = max(10.0, median_h * 0.65)

    sorted_blocks = sorted(blocks, key=lambda b: (b.y_center, b.x_center))
    rows: list[list[OCRBlock]] = []
    row_y_means: list[float] = []

    for blk in sorted_blocks:
        placed = False
        for idx, y_mean in enumerate(row_y_means):
            if abs(blk.y_center - y_mean) <= y_tol:
                rows[idx].append(blk)
                row_y_means[idx] = sum(b.y_center for b in rows[idx]) / len(rows[idx])
                placed = True
                break
        if not placed:
            rows.append([blk])
            row_y_means.append(blk.y_center)

    for r in rows:
        r.sort(key=lambda b: b.x_center)
    return rows


def _match_header_column(token: str) -> str | None:
    upper = re.sub(r"[^A-Z0-9# ]", "", token.upper()).strip()
    if not upper:
        return None
    for field_name, aliases in HEADER_SYNONYMS.items():
        for alias in aliases:
            if upper == alias or alias in upper.split():
                return field_name
    return None


def _detect_header_row(rows: list[list[OCRBlock]]) -> tuple[int | None, dict[str, float]]:
    best_idx: int | None = None
    best_cols: dict[str, float] = {}

    for idx, row in enumerate(rows):
        cols: dict[str, float] = {}
        for blk in row:
            col = _match_header_column(blk.text)
            if col and col not in cols:
                cols[col] = blk.x_center
        if len(cols) >= 2 and ("player" in cols or "kills" in cols or "team" in cols):
            if len(cols) > len(best_cols):
                best_idx = idx
                best_cols = cols
    return best_idx, best_cols


def _extract_banner_metadata(rows: list[list[OCRBlock]], header_idx: int | None) -> tuple[str | None, int | None]:
    banner_rows = rows[:header_idx] if header_idx is not None else rows[:3]
    tournament_name: str | None = None
    match_number: int | None = None

    for row in banner_rows:
        line = " ".join(b.text for b in row)
        m_match = re.search(r"MATCH\s*#?\s*(\d{1,3})", line, re.IGNORECASE)
        if m_match and match_number is None:
            match_number = int(m_match.group(1))
        if tournament_name is None and len(line) >= 5 and any(
            k in line.upper() for k in ("SERIES", "CUP", "PRO", "LEAGUE", "BGIS", "BMPS", "PMGC", "TOURNAMENT", "SCRIMS")
        ):
            tournament_name = line.strip()[:120]

    return tournament_name, match_number


def parse_bgmi_scoreboard(blocks: list[OCRBlock]) -> ParsedScoreboard:
    rows = _group_blocks_into_rows(blocks)
    if not rows:
        return ParsedScoreboard(tournament_name=None, match_number=None, rows=[])

    header_idx, col_centers = _detect_header_row(rows)
    tournament_name, match_number = _extract_banner_metadata(rows, header_idx)

    data_rows = rows[header_idx + 1 :] if header_idx is not None else rows
    parsed_rows: list[ParsedPlayerRow] = []

    for row in data_rows:
        row_text_upper = " ".join(b.text.upper() for b in row)
        if any(sw in row_text_upper for sw in ("MATCH #", "STANDINGS", "LEADERBOARD", "PLAYER STATISTICS")) and len(row) <= 3:
            continue
        if len(row) < 2:
            continue

        if col_centers:
            parsed = _parse_row_with_columns(row, col_centers)
        else:
            parsed = _parse_row_heuristic(row)

        if parsed is not None:
            parsed_rows.append(parsed)

    return ParsedScoreboard(
        tournament_name=tournament_name,
        match_number=match_number,
        rows=parsed_rows,
    )


def _parse_row_with_columns(row: list[OCRBlock], col_centers: dict[str, float]) -> ParsedPlayerRow | None:
    assigned: dict[str, list[OCRBlock]] = {k: [] for k in col_centers}

    for blk in row:
        nearest_col = min(col_centers.keys(), key=lambda c: abs(blk.x_center - col_centers[c]))
        assigned[nearest_col].append(blk)

    def join_col(col_name: str) -> tuple[str | None, float | None]:
        blks = assigned.get(col_name) or []
        if not blks:
            return None, None
        txt = " ".join(b.text for b in blks).strip()
        conf = sum(b.confidence for b in blks) / len(blks)
        return txt, round(float(conf), 4)

    field_confs: dict[str, float] = {}
    player_txt, p_conf = join_col("player")
    team_txt, t_conf = join_col("team")
    kills_txt, k_conf = join_col("kills")
    dmg_txt, d_conf = join_col("damage")
    assists_txt, a_conf = join_col("assists")
    place_txt, pl_conf = join_col("placement")
    surv_txt, s_conf = join_col("survival_time")

    if not player_txt and team_txt:
        # Fallback if a layout only has team or swapped columns
        player_txt, p_conf = team_txt, t_conf

    if not player_txt or player_txt.upper() in STOP_WORDS or _parse_int(player_txt) is not None:
        return None

    kills = _parse_int(kills_txt) if kills_txt else None
    damage = _parse_int(dmg_txt) if dmg_txt else None
    assists = _parse_int(assists_txt) if assists_txt else None
    placement = _parse_int(place_txt) if place_txt else None
    survival_time = _parse_survival_time(surv_txt) if surv_txt else None

    # Require at least one numerical stat so random banner lines aren't stored as players
    if kills is None and damage is None and assists is None and placement is None:
        return None

    if p_conf is not None:
        field_confs["player_name"] = p_conf
    if t_conf is not None:
        field_confs["team_name"] = t_conf
    if k_conf is not None and kills is not None:
        field_confs["kills"] = k_conf
    if d_conf is not None and damage is not None:
        field_confs["damage"] = d_conf
    if a_conf is not None and assists is not None:
        field_confs["assists"] = a_conf
    if pl_conf is not None and placement is not None:
        field_confs["placement"] = pl_conf
    if s_conf is not None and survival_time is not None:
        field_confs["survival_time"] = s_conf

    confs = list(field_confs.values())
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0

    return ParsedPlayerRow(
        raw_player_name=player_txt,
        raw_team_name=team_txt,
        kills=kills,
        damage=damage,
        assists=assists,
        placement=placement,
        survival_time=survival_time,
        confidence_score=avg_conf,
        confidence_tier=classify_confidence(avg_conf),
        field_confidences=field_confs,
        raw_row_blocks=[b.to_dict() for b in row],
    )


def _parse_row_heuristic(row: list[OCRBlock]) -> ParsedPlayerRow | None:
    texts: list[OCRBlock] = []
    numbers: list[tuple[int, OCRBlock]] = []
    survival_time: str | None = None
    placement: int | None = None
    field_confs: dict[str, float] = {}

    for idx, blk in enumerate(row):
        surv = _parse_survival_time(blk.text)
        if surv and survival_time is None:
            survival_time = surv
            field_confs["survival_time"] = round(blk.confidence, 4)
            continue

        if blk.text.strip().startswith("#") and placement is None:
            val = _parse_int(blk.text)
            if val is not None:
                placement = val
                field_confs["placement"] = round(blk.confidence, 4)
                continue

        num = _parse_int(blk.text)
        if num is not None:
            if idx == 0 and num <= 25 and placement is None:
                placement = num
                field_confs["placement"] = round(blk.confidence, 4)
            else:
                numbers.append((num, blk))
        else:
            if blk.text.upper() not in STOP_WORDS:
                texts.append(blk)

    if not texts or not numbers:
        return None

    # Heuristic: if 2 text columns on left, first is team, second is player; if 1, it's player
    if len(texts) >= 2:
        raw_team = texts[0].text
        raw_player = texts[1].text
        field_confs["team_name"] = round(texts[0].confidence, 4)
        field_confs["player_name"] = round(texts[1].confidence, 4)
    else:
        raw_team = None
        raw_player = texts[0].text
        field_confs["player_name"] = round(texts[0].confidence, 4)

    kills: int | None = None
    damage: int | None = None
    assists: int | None = None

    for val, blk in numbers:
        if val >= 80 and damage is None:
            damage = val
            field_confs["damage"] = round(blk.confidence, 4)
        elif kills is None and val <= 50:
            kills = val
            field_confs["kills"] = round(blk.confidence, 4)
        elif assists is None and val <= 50:
            assists = val
            field_confs["assists"] = round(blk.confidence, 4)

    if kills is None and damage is None:
        return None

    confs = list(field_confs.values())
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0

    return ParsedPlayerRow(
        raw_player_name=raw_player,
        raw_team_name=raw_team,
        kills=kills,
        damage=damage,
        assists=assists,
        placement=placement,
        survival_time=survival_time,
        confidence_score=avg_conf,
        confidence_tier=classify_confidence(avg_conf),
        field_confidences=field_confs,
        raw_row_blocks=[b.to_dict() for b in row],
    )
