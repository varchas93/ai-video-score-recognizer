from pathlib import Path
from fastapi.testclient import TestClient

from app.database import Base, engine, SessionLocal
from app.main import app
from app.pipeline.bgmi_parser import parse_bgmi_scoreboard
from app.pipeline.ocr_engine import get_ocr_engine
from app.pipeline.sample_generator import generate_sample_bgmi_video
from app.pipeline.scoreboard_detector import ScoreboardDetector
from app.pipeline.video_ingestor import iter_sampled_frames


def setup_module() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_sample_bgmi_detection_and_ocr() -> None:
    sample_path = generate_sample_bgmi_video("test_sample_bgmi.mp4")
    assert Path(sample_path).exists()

    detector = ScoreboardDetector()
    ocr = get_ocr_engine()

    scoreboard_timestamps: list[float] = []
    parsed_players: list[str] = []

    for ts_sec, _idx, frame_bgr, _diff, _dhash in iter_sampled_frames(str(sample_path), interval_sec=1.0):
        vis = detector.detect_visual(frame_bgr)
        if vis.is_scoreboard:
            blocks = ocr.read_frame(frame_bgr)
            final = detector.confirm_with_ocr(vis, [b.text for b in blocks])
            if final.is_scoreboard:
                scoreboard_timestamps.append(ts_sec)
                parsed = parse_bgmi_scoreboard(blocks)
                for row in parsed.rows:
                    parsed_players.append(row.raw_player_name.upper())

    assert len(scoreboard_timestamps) >= 2
    assert any("JONATHAN" in p for p in parsed_players)
    assert any("GOBLIN" in p for p in parsed_players)


def test_api_end_to_end_demo_and_correction_and_export() -> None:
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200

        # Create demo video without background thread so we test synchronously or wait
        sample_path = generate_sample_bgmi_video("test_api_bgmi.mp4")
        res = client.post(
            "/api/videos?auto_start=false",
            json={
                "title": "API Test Match",
                "local_path": str(sample_path),
                "source_type": "local",
                "tournament_name": "BGIS Test",
                "match_number": 1,
                "frame_interval_sec": 1.0,
            },
        )
        assert res.status_code == 200
        video_id = res.json()["id"]

        # Run processor synchronously in test
        import threading
        from app.pipeline.processor import _run_video_job

        _run_video_job(video_id, threading.Event(), threading.Event())

        vid_res = client.get(f"/api/videos/{video_id}")
        assert vid_res.status_code == 200
        assert vid_res.json()["status"] == "Completed"
        assert vid_res.json()["scoreboard_frames_count"] >= 2

        stats_res = client.get(f"/api/statistics?video_source_id={video_id}")
        assert stats_res.status_code == 200
        stats = stats_res.json()
        assert len(stats) >= 5

        first_stat = stats[0]
        patch_res = client.patch(
            f"/api/statistics/{first_stat['id']}",
            json={"kills": (first_stat["kills"] or 0) + 1, "note": "Verified kill feed"},
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["is_corrected"] is True
        assert updated["raw_player_name"] == first_stat["raw_player_name"]

        hist_res = client.get(f"/api/history?statistic_id={first_stat['id']}")
        assert hist_res.status_code == 200
        actions = [h["action"] for h in hist_res.json()]
        assert "manual_correction" in actions

        csv_res = client.get(f"/api/statistics/export?format=csv&video_source_id={video_id}")
        assert csv_res.status_code == 200
        assert "Player" in csv_res.text

        xlsx_res = client.get(f"/api/statistics/export?format=xlsx&video_source_id={video_id}")
        assert xlsx_res.status_code == 200
        assert len(xlsx_res.content) > 100
