from pathlib import Path
import cv2
import numpy as np

from app.config import settings


def _draw_gameplay_frame(frame_idx: int) -> np.ndarray:
    """Create a synthetic gameplay/transition frame (non-scoreboard)."""
    img = np.zeros((720, 1280, 3), dtype=np.uint8)
    # Sky / terrain gradient
    for y in range(720):
        t = y / 720.0
        img[y, :, 0] = int(35 + 40 * (1 - t))
        img[y, :, 1] = int(60 + 60 * t)
        img[y, :, 2] = int(50 + 30 * (1 - t))
    # Moving mini-map / crosshair HUD elements
    shift = (frame_idx * 35) % 400
    cv2.rectangle(img, (1050, 40), (1240, 230), (30, 45, 35), -1)
    cv2.rectangle(img, (1050, 40), (1240, 230), (180, 200, 180), 2)
    cv2.circle(img, (640, 360), 18, (255, 255, 255), 1)
    cv2.rectangle(img, (220 + shift, 380), (340 + shift, 520), (45, 55, 70), -1)
    cv2.putText(img, "ERANGEL - PHASE 4 | ALIVE 16", (40, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (240, 240, 240), 2)
    return img


def _draw_bgmi_scoreboard(
    title: str,
    subtitle: str,
    rows: list[tuple[str, str, str, str, str, str, str]],
) -> np.ndarray:
    """Render a crisp 1280x720 BGMI esports broadcast scoreboard frame."""
    img = np.full((720, 1280, 3), (18, 22, 32), dtype=np.uint8)

    # Top banner
    cv2.rectangle(img, (60, 40), (1220, 125), (28, 36, 54), -1)
    cv2.rectangle(img, (60, 40), (1220, 125), (245, 175, 45), 2)
    cv2.putText(img, title, (90, 82), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (245, 190, 60), 2, cv2.LINE_AA)
    cv2.putText(img, subtitle, (90, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (215, 225, 240), 1, cv2.LINE_AA)

    # Column headers
    cols_x = [85, 185, 400, 660, 790, 935, 1075]
    headers = ["RANK", "TEAM", "PLAYER", "KILLS", "DAMAGE", "ASSISTS", "SURVIVAL"]
    cv2.rectangle(img, (60, 145), (1220, 195), (38, 48, 70), -1)
    for x, h in zip(cols_x, headers):
        cv2.putText(img, h, (x, 178), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 210, 90), 2, cv2.LINE_AA)

    # Table rows
    y = 215
    for idx, row in enumerate(rows):
        bg = (26, 32, 46) if idx % 2 == 0 else (32, 40, 56)
        cv2.rectangle(img, (60, y), (1220, y + 60), bg, -1)
        cv2.line(img, (60, y + 60), (1220, y + 60), (55, 68, 92), 1)
        for x, val in zip(cols_x, row):
            cv2.putText(img, val, (x, y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (242, 246, 252), 2, cv2.LINE_AA)
        y += 66

    return img


def generate_sample_bgmi_video(filename: str = "sample_bgmi_match1.mp4") -> Path:
    """
    Generate an 8-second 1280x720 BGMI match highlight + scoreboard MP4 for instant offline testing.
    Includes:
    - 0-2s: Gameplay frames (should be skipped by scoreboard detector)
    - 2-4s: Mid-match Team Standings / Scoreboard #1
    - 4-5s: Gameplay transition
    - 5-8s: Final Match 1 Player Statistics Screen (updated kills & damage)
    """
    out_path = settings.videos_dir / filename
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, 10.0, (1280, 720))
    if not writer.isOpened():
        raise RuntimeError(f"Unable to initialize VideoWriter for {out_path}")

    board_mid = _draw_bgmi_scoreboard(
        "BGIS 2026 GRAND FINALS - MATCH 1",
        "LIVE PLAYER STATISTICS STANDINGS",
        [
            ("#1", "SOUL", "JONATHAN", "5", "920", "2", "18:40"),
            ("#1", "SOUL", "GOBLIN", "4", "780", "3", "18:40"),
            ("#2", "GODLIKE", "NEYOO", "4", "845", "1", "18:12"),
            ("#3", "XSPARK", "SPRAYGOD", "3", "610", "2", "17:05"),
            ("#4", "ENTITY", "SAUMRAJ", "2", "490", "1", "16:20"),
        ],
    )

    board_final = _draw_bgmi_scoreboard(
        "BGIS 2026 GRAND FINALS - MATCH 1",
        "MATCH RESULTS & PLAYER STATISTICS - WWCD",
        [
            ("#1", "SOUL", "JONATHAN", "8", "1420", "3", "26:15"),
            ("#1", "SOUL", "GOBLIN", "6", "1105", "4", "26:15"),
            ("#2", "GODLIKE", "NEYOO", "5", "990", "2", "25:48"),
            ("#3", "XSPARK", "SPRAYGOD", "4", "760", "2", "23:10"),
            ("#4", "ENTITY", "SAUMRAJ", "3", "640", "1", "21:55"),
            ("#5", "ORANGUTAN", "AKOP", "2", "510", "1", "20:04"),
        ],
    )

    try:
        # 0-2s gameplay (20 frames)
        for i in range(20):
            writer.write(_draw_gameplay_frame(i))
        # 2-4s mid-match scoreboard (20 identical frames -> tests deduplication!)
        for _ in range(20):
            writer.write(board_mid)
        # 4-5s gameplay (10 frames)
        for i in range(10):
            writer.write(_draw_gameplay_frame(i + 20))
        # 5-8s final scoreboard (30 frames -> tests updated stats!)
        for _ in range(30):
            writer.write(board_final)
    finally:
        writer.release()

    return out_path
