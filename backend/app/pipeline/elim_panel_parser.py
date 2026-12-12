from collections import Counter
from dataclasses import dataclass, field
import re
import statistics
import cv2
import numpy as np

from app.pipeline.ocr_engine import OCRAdapter, OCRBlock


HEADER_IGNORE_WORDS = {"ELIMS", "ELIM", "ELIMINATIONS", "KILLS", "KILL", "TEAM", "TOTAL"}


@dataclass
class ParsedElimPlayer:
    player_name: str
    individual_eliminations: int | None
    player_name_confidence: float
    elimination_confidence: float | None
    raw_player_text: str
    needs_review: bool


@dataclass
class ParsedElimPanel:
    panel_valid: bool
    team_name: str | None
    team_eliminations: int | None
    overall_confidence: float
    players: list[ParsedElimPlayer] = field(default_factory=list)
    raw_lines: list[str] = field(default_factory=list)


def _group_blocks_by_row(blocks: list[OCRBlock]) -> list[list[OCRBlock]]:
    if not blocks:
        return []
    heights = [b.height for b in blocks if b.height > 2]
    median_h = statistics.median(heights) if heights else 24.0
    y_tol = max(10.0, median_h * 0.65)

    sorted_blocks = sorted(blocks, key=lambda b: (b.y_center, b.x_center))
    rows: list[list[OCRBlock]] = []
    row_y: list[float] = []

    for blk in sorted_blocks:
        placed = False
        for i, y_m in enumerate(row_y):
            if abs(blk.y_center - y_m) <= y_tol:
                rows[i].append(blk)
                row_y[i] = sum(b.y_center for b in rows[i]) / len(rows[i])
                placed = True
                break
        if not placed:
            rows.append([blk])
            row_y.append(blk.y_center)

    for r in rows:
        r.sort(key=lambda b: b.x_center)
    return rows


def _parse_strict_int(text: str) -> int | None:
    cleaned = text.strip()
    if re.fullmatch(r"\d{1,2}", cleaned):
        return int(cleaned)
    return None


def _is_uncertain_name(name: str, conf: float) -> bool:
    if conf < 0.70:
        return True
    alnum = re.sub(r"[^A-Za-z0-9]", "", name)
    if len(alnum) < 2:
        return True
    # Garbled / placeholder characters from partial occlusion
    if any(ch in name for ch in ("?", "*", "|", "~", "#", "\ufffd")):
        return True
    return False


def _parse_header_row(row: list[OCRBlock]) -> tuple[str | None, int | None, float | None]:
    """
    Extract team name/abbreviation and total team eliminations from the top panel bar.
    Examples: 'BM' + '4', 'BM 4', 'TEAM BM' + 'ELIMS 4'.
    """
    team_tokens: list[OCRBlock] = []
    team_elims: int | None = None
    elim_conf: float | None = None

    for blk in row:
        txt = blk.text.strip()
        num = _parse_strict_int(txt)
        if num is not None:
            team_elims = num
            elim_conf = blk.confidence
            continue

        # Handle glued/spaced label+digit like 'Elims4', 'Elims 4', 'Elims: 4', 'Kills 4'
        m_label = re.match(r"^(?:ELIMS?|KILLS?|ELIMINATIONS?|TOTAL)\s*[:#-]?\s*(\d{1,2})$", txt, re.IGNORECASE)
        if m_label:
            team_elims = int(m_label.group(1))
            elim_conf = blk.confidence
            continue

        # Handle merged 'BM 4'
        m_merged = re.match(r"^(.+?)\s+(\d{1,2})$", txt)
        if m_merged:
            prefix = m_merged.group(1).strip()
            if prefix.upper() not in HEADER_IGNORE_WORDS and prefix:
                team_tokens.append(
                    OCRBlock(
                        text=prefix,
                        confidence=blk.confidence,
                        bbox=blk.bbox,
                        x_min=blk.x_min,
                        y_min=blk.y_min,
                        x_max=blk.x_max,
                        y_max=blk.y_max,
                        x_center=blk.x_center,
                        y_center=blk.y_center,
                        height=blk.height,
                    )
                )
            team_elims = int(m_merged.group(2))
            elim_conf = blk.confidence
            continue

        if txt.upper() not in HEADER_IGNORE_WORDS:
            team_tokens.append(blk)

    if not team_tokens and team_elims is None:
        return None, None, None

    team_name = " ".join(b.text.strip() for b in team_tokens).strip() or None
    if team_tokens:
        t_conf = sum(b.confidence for b in team_tokens) / len(team_tokens)
    else:
        t_conf = elim_conf
    return team_name, team_elims, t_conf


def _parse_player_row(row: list[OCRBlock], panel_width: float) -> ParsedElimPlayer | None:
    """
    Extract player name and individual elimination count from a single squad row.
    Preserves raw OCR text and never invents 0 for unreadable/missing elimination counts.
    """
    raw_row_text = " ".join(b.text.strip() for b in row).strip()
    if not raw_row_text:
        return None

    # Ignore pure header noise lines
    if raw_row_text.upper() in HEADER_IGNORE_WORDS:
        return None

    name_blocks: list[OCRBlock] = []
    elim_count: int | None = None
    elim_conf: float | None = None

    right_boundary = panel_width * 0.72

    for idx, blk in enumerate(row):
        txt = blk.text.strip()
        num = _parse_strict_int(txt)
        # An elimination count sits on the right side or as a trailing standalone integer block
        if num is not None and (blk.x_center >= right_boundary or (idx == len(row) - 1 and len(row) >= 2)):
            elim_count = num
            elim_conf = round(float(blk.confidence), 4)
            continue

        # If a single block merged name and space-separated trailing count: 'BM Quantum3 2'
        if idx == len(row) - 1:
            m_merged = re.match(r"^(.+?)\s+(\d{1,2})$", txt)
            if m_merged and not m_merged.group(1).strip().isdigit():
                name_part = m_merged.group(1).strip()
                elim_count = int(m_merged.group(2))
                elim_conf = round(float(blk.confidence), 4)
                name_blocks.append(
                    OCRBlock(
                        text=name_part,
                        confidence=blk.confidence,
                        bbox=blk.bbox,
                        x_min=blk.x_min,
                        y_min=blk.y_min,
                        x_max=blk.x_max,
                        y_max=blk.y_max,
                        x_center=blk.x_center,
                        y_center=blk.y_center,
                        height=blk.height,
                    )
                )
                continue

        name_blocks.append(blk)

    if not name_blocks:
        # Row had a readable elimination count on the right but unreadable player name on the left
        if elim_count is not None:
            return ParsedElimPlayer(
                player_name="[UNREADABLE]",
                individual_eliminations=elim_count,
                player_name_confidence=0.0,
                elimination_confidence=elim_conf,
                raw_player_text=raw_row_text,
                needs_review=True,
            )
        return None

    player_name = " ".join(b.text.strip() for b in name_blocks).strip()
    if _parse_strict_int(player_name) is not None:
        return None

    name_conf = round(sum(b.confidence for b in name_blocks) / len(name_blocks), 4)
    needs_review = _is_uncertain_name(player_name, name_conf)

    return ParsedElimPlayer(
        player_name=player_name,
        individual_eliminations=elim_count,
        player_name_confidence=name_conf,
        elimination_confidence=elim_conf,
        raw_player_text=raw_row_text,
        needs_review=needs_review,
    )


def parse_elim_panel(blocks: list[OCRBlock], panel_width: float) -> ParsedElimPanel:
    """
    Parse cropped PUBG Mobile / BGMI upper-left elimination panel OCR blocks.
    """
    rows = _group_blocks_by_row(blocks)
    if not rows:
        return ParsedElimPanel(
            panel_valid=False,
            team_name=None,
            team_eliminations=None,
            overall_confidence=0.0,
            players=[],
            raw_lines=[],
        )

    raw_lines = [" ".join(b.text.strip() for b in r) for r in rows]

    # Decide if row 0 is a header row (short team tag / team elim count) or directly a player row
    header_team, header_elims, header_conf = _parse_header_row(rows[0])
    is_row0_header = (
        len(rows) >= 2
        and (
            header_elims is not None
            or (header_team is not None and len(header_team) <= 10 and " " not in header_team.strip())
        )
    )

    if is_row0_header:
        team_name = header_team
        team_eliminations = header_elims
        player_rows = rows[1:]
    else:
        team_name = None
        team_eliminations = None
        header_conf = None
        player_rows = rows

    players: list[ParsedElimPlayer] = []
    for r in player_rows:
        p = _parse_player_row(r, panel_width=panel_width)
        if p is not None:
            players.append(p)

    # Fallback: if team_name still missing (e.g. header uses graphic team logo),
    # infer from the majority clan prefix shared across player rows (e.g., 'BM')
    if not team_name and len(players) >= 2:
        prefixes = [
            p.player_name.split()[0]
            for p in players
            if " " in p.player_name and 2 <= len(p.player_name.split()[0]) <= 6
        ]
        if prefixes:
            top_prefix, count = Counter(prefixes).most_common(1)[0]
            if count >= 2:
                team_name = top_prefix

    if not players and not team_name:
        return ParsedElimPanel(
            panel_valid=False,
            team_name=None,
            team_eliminations=None,
            overall_confidence=0.0,
            players=[],
            raw_lines=raw_lines,
        )

    confs = [p.player_name_confidence for p in players]
    confs.extend(p.elimination_confidence for p in players if p.elimination_confidence is not None)
    if header_conf is not None:
        confs.append(header_conf)
    overall = round(sum(confs) / len(confs), 4) if confs else 0.0

    return ParsedElimPanel(
        panel_valid=len(players) > 0,
        team_name=team_name,
        team_eliminations=team_eliminations,
        overall_confidence=overall,
        players=players[:4],
        raw_lines=raw_lines,
    )


def supplement_row_eliminations(
    parsed: ParsedElimPanel,
    preprocessed_bgr: np.ndarray,
    blocks: list[OCRBlock],
    ocr_engine: OCRAdapter,
    panel_x_bounds: tuple[int, int],
) -> ParsedElimPanel:
    """
    For any parsed player row where full-panel detection missed a small right-side digit
    (common with single isolated digits like '1' or '2' in broadcast fonts), inspect the
    aligned right-hand digit column and run crop-level recognition when bright strokes exist.
    Leaves individual_eliminations as None when no digit strokes are visible.
    """
    if not parsed.panel_valid or not parsed.players:
        return parsed

    rows = _group_blocks_by_row(blocks)
    if not rows:
        return parsed

    # Align player rows (skip header row if present)
    header_team, header_elims, _ = _parse_header_row(rows[0])
    start_idx = 1 if (
        len(rows) >= 2
        and (
            header_elims is not None
            or (header_team is not None and len(header_team) <= 10 and " " not in header_team.strip())
        )
    ) else 0
    player_block_rows = rows[start_idx:]

    px1, px2 = panel_x_bounds
    panel_w = max(1, px2 - px1)
    max_name_x = max(
        (b.x_max for r in player_block_rows for b in r if _parse_strict_int(b.text) is None),
        default=px1 + int(panel_w * 0.55),
    )

    # Anchor digit column to header right edge when header exists (e.g. 'Elims4' aligns above digits)
    if start_idx == 1 and rows[0]:
        hdr_right = max(b.x_max for b in rows[0])
        x_left = max(int(max_name_x) + 12, int(hdr_right) - 20)
        x_right = min(preprocessed_bgr.shape[1], int(hdr_right) + 70)
    else:
        x_left = max(0, min(preprocessed_bgr.shape[1] - 1, px1 + int(round(panel_w * 0.72))))
        x_right = max(x_left + 1, min(preprocessed_bgr.shape[1], px1 + int(round(panel_w * 0.94))))

    for player, row_blks in zip(parsed.players, player_block_rows):
        if player.individual_eliminations is not None:
            continue

        y1 = max(0, int(min(b.y_min for b in row_blks)) - 4)
        y2 = min(preprocessed_bgr.shape[0], int(max(b.y_max for b in row_blks)) + 4)
        if y2 <= y1 or x_right <= x_left:
            continue

        strip = preprocessed_bgr[y1:y2, x_left:x_right]
        gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
        mask = (gray > 142).astype(np.uint8)
        num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)

        # Keep digit-like bright components (ignore tiny specks and wide border bars)
        digit_boxes: list[tuple[int, int, int, int]] = []
        for lbl in range(1, num_labels):
            cx, cy, cw, ch, area = stats[lbl]
            if area >= 15 and ch >= max(8, strip.shape[0] // 3) and cw <= strip.shape[1] * 0.75:
                digit_boxes.append((int(cx), int(cy), int(cx + cw), int(cy + ch)))

        if not digit_boxes:
            continue

        # Take the leftmost valid digit cluster (avoids right-edge border markings)
        digit_boxes.sort(key=lambda box: box[0])
        dx1, dy1, dx2, dy2 = digit_boxes[0]
        # Merge adjacent digit of a 2-digit number if within 18px horizontally
        for bx1, by1, bx2, by2 in digit_boxes[1:]:
            if bx1 - dx2 <= 18:
                dx2 = max(dx2, bx2)
                dy1 = min(dy1, by1)
                dy2 = max(dy2, by2)

        cx1 = max(0, dx1 - 6)
        cx2 = min(strip.shape[1], dx2 + 6)
        cy1 = max(0, dy1 - 6)
        cy2 = min(strip.shape[0], dy2 + 6)
        crop = strip[cy1:cy2, cx1:cx2]
        bg_val = tuple(int(v) for v in np.median(strip, axis=(0, 1)))
        padded = cv2.copyMakeBorder(crop, 6, 6, 20, 20, cv2.BORDER_CONSTANT, value=bg_val)

        rec = ocr_engine.recognize_crop(padded)
        if rec:
            txt, conf = rec
            num = _parse_strict_int(txt)
            if num is not None and conf >= 0.35:
                player.individual_eliminations = num
                player.elimination_confidence = round(conf, 4)

    confs = [p.player_name_confidence for p in parsed.players]
    confs.extend(p.elimination_confidence for p in parsed.players if p.elimination_confidence is not None)
    if confs:
        parsed.overall_confidence = round(sum(confs) / len(confs), 4)
    return parsed
