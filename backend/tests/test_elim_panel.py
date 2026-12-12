import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.main import app
from app.pipeline.elim_panel_detector import (
    ROIBox,
    crop_roi,
    detect_elim_panel_visual,
    preprocess_panel_roi,
)
from app.pipeline.elim_panel_parser import parse_elim_panel
from app.pipeline.elim_processor import process_elim_video_job
from app.pipeline.ocr_engine import get_ocr_engine
from app.pipeline.sample_generator import (
    _draw_gameplay_frame,
    _draw_upper_left_elim_panel,
    generate_sample_elim_panel_video,
)


def setup_module() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _write_clip(name: str, frames: list[np.ndarray], fps: float = 2.0) -> bytes:
    path = settings.videos_dir / name
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
    for f in frames:
        writer.write(f)
    writer.release()
    return path.read_bytes()


def test_1_to_6_full_elimination_panel_scenarios() -> None:
    """
    Covers Tests 1–6 in one multi-scene PUBG/BGMI clip:
    - Test 1: Panel visible with 4 players (BM, Team Elims=4, JADESI2e blank, Quantum3=2, Raven8=1, ACRON=1)
              and ignores right-side distractors.
    - Test 2: Panel disappears during gameplay -> skipped without empty records.
    - Test 3: Panel reappears -> resumes recognition.
    - Test 4: Elimination count changes (Quantum3 2 -> 3) -> saves new historical observation.
    - Test 5: Identical frames repeated -> deduplicated (duplicate_observations_prevented > 0).
    - Test 6: Partially occluded/unclear player name -> saved with lower confidence & needs_review=True.
    """
    sample_path = generate_sample_elim_panel_video("test_elim_scenarios.mp4")
    clip_bytes = sample_path.read_bytes()

    with TestClient(app) as client:
        res = client.post(
            "/api/elim/jobs/upload?auto_start=false",
            files={"file": ("test_elim_scenarios.mp4", clip_bytes, "video/mp4")},
            data={"frame_interval_sec": "0.5"},
        )
        assert res.status_code == 200
        job = res.json()
        job_id = job["id"]

        local_clip = settings.videos_dir / job_id / "test_elim_scenarios.mp4"
        process_elim_video_job(job_id, local_clip)

        job_after = client.get(f"/api/elim/jobs/{job_id}").json()
        assert job_after["processing_status"] == "Completed"
        assert job_after["total_frames_processed"] >= 15
        # Test 5: repeated identical frames prevented
        assert job_after["duplicate_observations_prevented"] >= 4

        obs_list = client.get(f"/api/elim/jobs/{job_id}/observations").json()
        # Should have at least 3 distinct observations: panel_a (t=0), panel_b (t=6), panel_c (t=8)
        assert len(obs_list) >= 3

        # Test 1: Verify first observation extracted all 4 players & ignored right-side distractor
        first_obs = obs_list[0]
        assert first_obs["team_name"] == "BM"
        assert first_obs["team_eliminations"] == 4
        assert len(first_obs["players"]) == 4

        all_names = [p["player_name"] for o in obs_list for p in o["players"]]
        assert not any("RIGHT_DISTRACTOR" in n or "FAKE_KILLFEED" in n for n in all_names)

        q_first = next(p for p in first_obs["players"] if "Quantum" in p["player_name"])
        assert q_first["individual_eliminations"] == 2

        jade_first = next(p for p in first_obs["players"] if "JADES" in p["player_name"])
        # Do not invent 0 when no elimination digit is rendered
        assert jade_first["individual_eliminations"] is None

        # Test 2 & 3: No observations stored during gameplay absence (t=4.0..5.5s)
        obs_timestamps = [o["video_timestamp"] for o in obs_list]
        assert not any(3.9 <= ts <= 5.6 for ts in obs_timestamps)
        assert any(ts >= 5.9 for ts in obs_timestamps)

        # Test 4: Historical observation preserved when Quantum3 changes from 2 -> 3
        quantum_history = [
            (o["video_timestamp"], p["individual_eliminations"])
            for o in obs_list
            for p in o["players"]
            if "Quantum" in p["player_name"]
        ]
        assert len(quantum_history) >= 2
        assert quantum_history[0][1] == 2
        assert any(elims == 3 for _, elims in quantum_history[1:])

        # Test 6: Partially occluded/unclear row flagged for review with lower confidence
        last_obs = obs_list[-1]
        assert any(p["needs_review"] is True for p in last_obs["players"])

        # Verify cropped screenshot endpoint & Excel/CSV exports
        img_res = client.get(first_obs["cropped_image_url"])
        assert img_res.status_code == 200
        assert len(img_res.content) > 500

        xlsx_res = client.get(f"/api/elim/export?format=xlsx&video_job_id={job_id}")
        assert xlsx_res.status_code == 200
        assert len(xlsx_res.content) > 200

        csv_res = client.get(f"/api/elim/export?format=csv&video_job_id={job_id}")
        assert csv_res.status_code == 200
        assert "Quantum3" in csv_res.text


def test_7_upload_same_clip_twice_isolated_jobs() -> None:
    """Test 7: Uploading the same clip twice creates separate jobs with zero cross-job contamination."""
    bg = _draw_gameplay_frame(2)
    cv2.rectangle(bg, (0, 0), (500, 90), (45, 75, 65), -1)
    frame = _draw_upper_left_elim_panel(
        bg,
        "BM",
        2,
        [("BM Quantum3", 2), ("BM ACRON", 0)],
    )
    clip_bytes = _write_clip("same_clip.mp4", [frame, frame], fps=2.0)

    with TestClient(app) as client:
        r1 = client.post(
            "/api/elim/jobs/upload?auto_start=false",
            files={"file": ("same_clip.mp4", clip_bytes, "video/mp4")},
        )
        r2 = client.post(
            "/api/elim/jobs/upload?auto_start=false",
            files={"file": ("same_clip.mp4", clip_bytes, "video/mp4")},
        )
        assert r1.status_code == 200 and r2.status_code == 200
        id1, id2 = r1.json()["id"], r2.json()["id"]
        assert id1 != id2

        process_elim_video_job(id1, settings.videos_dir / id1 / "same_clip.mp4")
        process_elim_video_job(id2, settings.videos_dir / id2 / "same_clip.mp4")

        obs1 = client.get(f"/api/elim/jobs/{id1}/observations").json()
        obs2 = client.get(f"/api/elim/jobs/{id2}/observations").json()
        assert len(obs1) == 1 and len(obs2) == 1
        assert obs1[0]["video_job_id"] == id1
        assert obs2[0]["video_job_id"] == id2
        assert obs1[0]["id"] != obs2[0]["id"]


def test_8_supabase_connection_failure_reported_clearly(monkeypatch) -> None:
    """Test 8: When Supabase connection fails, report clear error and never claim persistence succeeded."""
    import app.routers.elim_jobs as elim_router

    monkeypatch.setattr(
        elim_router,
        "check_db_connection",
        lambda: (False, "could not connect to Supabase PostgreSQL host"),
    )

    with TestClient(app) as client:
        status_res = client.get("/api/elim/supabase-status")
        assert status_res.status_code == 200
        assert status_res.json()["database_connected"] is False
        assert "Supabase" in status_res.json()["database_error"]

        upload_res = client.post(
            "/api/elim/jobs/upload",
            files={"file": ("clip.mp4", b"fake-mp4-bytes", "video/mp4")},
        )
        assert upload_res.status_code == 503
        assert "Supabase PostgreSQL unreachable" in upload_res.json()["detail"]


def test_roi_panel_detector_skips_blank_gameplay_frame() -> None:
    """Verify CV panel detector rejects plain gameplay scenes before OCR is invoked."""
    gameplay = _draw_gameplay_frame(5)
    cv2.rectangle(gameplay, (0, 0), (500, 90), (45, 75, 65), -1)
    roi = crop_roi(gameplay, ROIBox(x=0.01, y=0.02, w=0.26, h=0.26))
    det = detect_elim_panel_visual(roi)
    assert det.is_visible is False
