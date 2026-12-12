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


def _draw_upper_left_elim_panel(
    frame_bgr: np.ndarray,
    team_name: str,
    team_elims: int,
    players: list[tuple[str, int | None]],
    occlude_last_player: bool = False,
) -> np.ndarray:
    """
    Overlay a realistic PUBG Mobile / BGMI upper-left elimination panel matching the broadcast layout,
    including the top status bar above it and unrelated right-side / lower kill-feed distractors.
    """
    img = frame_bgr.copy()
    # Top status bar sits at y=0..24 (above default ROI y=0.040 -> 28.8px on 1280x720)
    cv2.rectangle(img, (16, 4), (280, 24), (20, 24, 32), -1)
    cv2.putText(img, "Remaining 59 | Team 16", (22, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (220, 225, 235), 1, cv2.LINE_AA)

    # Panel region fits inside default normalized ROI (x=0.012..0.177, y=0.040..0.260 -> 15..226 x 28..187 on 1280x720)
    x0, y0 = 18, 30
    panel_w = 195

    # Header bar (team name + Elims total)
    cv2.rectangle(img, (x0, y0), (x0 + panel_w, y0 + 26), (24, 30, 42), -1)
    cv2.rectangle(img, (x0, y0), (x0 + 4, y0 + 26), (240, 175, 40), -1)
    cv2.putText(img, team_name, (x0 + 10, y0 + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 215, 95), 2, cv2.LINE_AA)
    cv2.putText(img, f"Elims {team_elims}", (x0 + panel_w - 72, y0 + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)

    # Up to 4 stacked player rows
    y = y0 + 30
    for idx, (pname, elims) in enumerate(players):
        cv2.rectangle(img, (x0, y), (x0 + panel_w, y + 27), (18, 22, 32), -1)
        cv2.rectangle(img, (x0, y + 25), (x0 + panel_w, y + 27), (180, 75, 75) if idx == 2 else (75, 85, 100), -1)
        if occlude_last_player and idx == len(players) - 1:
            cv2.putText(img, pname, (x0 + 8, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.43, (125, 130, 140), 1, cv2.LINE_AA)
            roi_blur = img[y + 3 : y + 22, x0 + 6 : x0 + 135]
            img[y + 3 : y + 22, x0 + 6 : x0 + 135] = cv2.GaussianBlur(roi_blur, (7, 7), 2.5)
        else:
            cv2.putText(img, pname, (x0 + 8, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (245, 248, 255), 1, cv2.LINE_AA)
        if elims is not None:
            cv2.putText(img, str(elims), (x0 + panel_w - 20, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 225, 120), 1, cv2.LINE_AA)
        y += 30

    # Kill feed below panel (y > 205 -> outside ROI) & right-side scoreboard distractor
    cv2.putText(img, "FAKE_KILLFEED 88", (20, 225), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (240, 240, 240), 1, cv2.LINE_AA)
    cv2.rectangle(img, (930, 35), (1255, 120), (22, 26, 36), -1)
    cv2.putText(img, "RIGHT_DISTRACTOR 99", (945, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 240, 240), 1, cv2.LINE_AA)
    return img


def generate_sample_elim_panel_video(filename: str = "sample_bgmi_elim_panel.mp4") -> Path:
    """
    Generate a multi-scene 1280x720 PUBG/BGMI test clip (10s @ 2fps = 20 frames) covering:
    - t=0.0..1.5s: Panel visible with 4 players (BM, Team Elims=4, JADESI2e blank, Quantum3=2, Raven8=1, ACRON=1)
    - t=2.0..3.5s: Identical repeated frames (tests deduplication)
    - t=4.0..5.5s: Panel disappears during gameplay scene (tests panel-absent skipping)
    - t=6.0..7.5s: Panel reappears with updated eliminations (Quantum3=3, Team Elims=5)
    - t=8.0..9.5s: Partially obscured/blurry player name (tests low-confidence review flagging)
    """
    out_path = settings.videos_dir / filename
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_path), fourcc, 2.0, (1280, 720))
    if not writer.isOpened():
        raise RuntimeError(f"Unable to initialize VideoWriter for {out_path}")

    base_bg = _draw_gameplay_frame(1)
    # Remove default top-left text from _draw_gameplay_frame so only our panel occupies upper-left
    cv2.rectangle(base_bg, (0, 0), (500, 90), (45, 75, 65), -1)

    panel_a = _draw_upper_left_elim_panel(
        base_bg,
        "BM",
        4,
        [
            ("BM JADESI2e", None),
            ("BM Quantum3", 2),
            ("BM Raven8", 1),
            ("BM ACRON", 1),
        ],
    )
    panel_b = _draw_upper_left_elim_panel(
        base_bg,
        "BM",
        5,
        [
            ("BM JADESI2e", None),
            ("BM Quantum3", 3),
            ("BM Raven8", 1),
            ("BM ACRON", 1),
        ],
    )
    panel_c = _draw_upper_left_elim_panel(
        base_bg,
        "BM",
        5,
        [
            ("BM JADESI2e", None),
            ("BM Quantum3", 3),
            ("BM Raven8", 1),
            ("BM ????", 1),
        ],
        occlude_last_player=True,
    )

    try:
        # 4 frames (t=0.0, 0.5, 1.0, 1.5) -> initial panel
        for _ in range(4):
            writer.write(panel_a)
        # 4 frames (t=2.0, 2.5, 3.0, 3.5) -> identical repeated frames
        for _ in range(4):
            writer.write(panel_a)
        # 4 frames (t=4.0, 4.5, 5.0, 5.5) -> panel disappears during gameplay
        for i in range(4):
            no_panel = _draw_gameplay_frame(10 + i)
            cv2.rectangle(no_panel, (0, 0), (500, 90), (45, 75, 65), -1)
            writer.write(no_panel)
        # 4 frames (t=6.0, 6.5, 7.0, 7.5) -> panel reappears with Quantum3 = 3
        for _ in range(4):
            writer.write(panel_b)
        # 4 frames (t=8.0, 8.5, 9.0, 9.5) -> partially unreadable player name
        for _ in range(4):
            writer.write(panel_c)
    finally:
        writer.release()

    return out_path
