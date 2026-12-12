from dataclasses import dataclass
import cv2
import numpy as np


@dataclass
class DetectionResult:
    is_scoreboard: bool
    layout_type: str | None
    detector_score: float
    signals: dict[str, float]


BGMI_KEYWORDS = {
    "KILLS",
    "KILL",
    "ELIMS",
    "ELIM",
    "ELIMINATIONS",
    "DAMAGE",
    "DMG",
    "ASSISTS",
    "ASSIST",
    "RANK",
    "TEAM",
    "PLAYER",
    "PLAYERS",
    "SURVIVAL",
    "TIME",
    "WWCD",
    "CHICKEN",
    "STANDINGS",
    "LEADERBOARD",
    "MATCH",
    "PTS",
    "POINTS",
    "FINISHING",
    "MVP",
    "TOP FRAGGERS",
    "STATS",
    "TOTAL",
    "ALIVE",
}


class ScoreboardDetector:
    """
    Visual + keyword-assisted scoreboard detector for BGMI/PUBG broadcasts.
    Designed to filter out gameplay/camera frames and identify tabular stat screens.
    """

    def detect_visual(self, frame_bgr: np.ndarray) -> DetectionResult:
        h, w = frame_bgr.shape[:2]
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)

        # 1. Edge density in central scoreboard region (tabular overlays have structured edges)
        roi = gray[int(h * 0.12) : int(h * 0.90), int(w * 0.06) : int(w * 0.94)]
        edges = cv2.Canny(roi, 60, 160)
        edge_density = float(np.mean(edges > 0))

        # 2. Horizontal row separator strength (scoreboards have repeated horizontal rows)
        sobel_y = cv2.Sobel(roi, cv2.CV_64F, 0, 1, ksize=3)
        row_profile = np.mean(np.abs(sobel_y), axis=1)
        strong_rows = float(np.sum(row_profile > np.percentile(row_profile, 85))) / max(1, len(row_profile))

        # 3. Overlay darkness / contrast consistency (esports overlays use dark panels + bright text)
        dark_ratio = float(np.mean(roi < 75))
        bright_text_ratio = float(np.mean(roi > 185))
        contrast_score = min(1.0, (dark_ratio * 1.1) * (1.0 + bright_text_ratio * 2.5))

        # Combine into pre-OCR visual score
        visual_score = (
            min(1.0, edge_density / 0.10) * 0.35
            + min(1.0, strong_rows / 0.25) * 0.25
            + min(1.0, contrast_score) * 0.40
        )
        visual_score = round(float(min(1.0, max(0.0, visual_score))), 4)

        is_candidate = visual_score >= 0.36
        return DetectionResult(
            is_scoreboard=is_candidate,
            layout_type="candidate_overlay" if is_candidate else None,
            detector_score=visual_score,
            signals={
                "edge_density": round(edge_density, 4),
                "strong_rows": round(strong_rows, 4),
                "dark_ratio": round(dark_ratio, 4),
                "bright_text_ratio": round(bright_text_ratio, 4),
            },
        )

    def confirm_with_ocr(self, visual: DetectionResult, ocr_texts: list[str]) -> DetectionResult:
        """Refine scoreboard classification and layout type using extracted OCR tokens."""
        joined = " ".join(t.upper() for t in ocr_texts)
        matched = [kw for kw in BGMI_KEYWORDS if kw in joined]
        keyword_hits = len(set(matched))

        # Identify layout type
        layout_type = visual.layout_type
        if any(k in joined for k in ("STANDINGS", "LEADERBOARD", "WWCD", "CHICKEN", "PTS")):
            layout_type = "match_standings"
        elif any(k in joined for k in ("MVP", "TOP FRAGGERS", "DAMAGE", "DMG", "ASSISTS")):
            layout_type = "player_stats_card"
        elif any(k in joined for k in ("KILLS", "ELIMS", "PLAYER", "TEAM")):
            layout_type = "scoreboard_table"
        elif "ALIVE" in joined:
            layout_type = "live_hud_scoreboard"

        keyword_score = min(1.0, keyword_hits / 4.0)
        combined = round(0.40 * visual.detector_score + 0.60 * keyword_score, 4)
        is_scoreboard = keyword_hits >= 2 or (keyword_hits >= 1 and visual.detector_score >= 0.45)

        return DetectionResult(
            is_scoreboard=is_scoreboard,
            layout_type=layout_type if is_scoreboard else None,
            detector_score=combined,
            signals={**visual.signals, "keyword_hits": float(keyword_hits)},
        )
