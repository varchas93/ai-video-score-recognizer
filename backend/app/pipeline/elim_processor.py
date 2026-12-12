from pathlib import Path
import time
import cv2
import numpy as np
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal
from app.models import (
    PlayerObservation,
    RecognitionLog,
    ScoreObservation,
    VideoJob,
    utcnow,
)
from app.pipeline.elim_panel_detector import (
    ROIBox,
    crop_roi,
    detect_elim_panel_visual,
    find_panel_x_bounds,
    preprocess_panel_roi,
)
from app.pipeline.elim_panel_parser import parse_elim_panel, supplement_row_eliminations
from app.pipeline.ocr_engine import get_ocr_engine
from app.pipeline.processor import broadcaster
from app.pipeline.video_ingestor import (
    compute_dhash,
    hamming_distance_hex,
    inspect_local_video,
)
from app.services.supabase_client import store_panel_crop


def _log_elim_event(
    db,
    job_id: str,
    status: str,
    frame_number: int | None = None,
    video_timestamp: float | None = None,
    error_details: str | None = None,
) -> None:
    entry = RecognitionLog(
        video_job_id=job_id,
        frame_number=frame_number,
        video_timestamp=video_timestamp,
        processing_status=status,
        error_details=error_details,
    )
    db.add(entry)
    db.commit()


def process_elim_video_job(job_id: str, local_video_path: str | Path) -> None:
    """
    Background worker for PUBG/BGMI upper-left elimination panel recognition.
    Workflow:
      Inspect video -> Sample frames at interval -> Crop upper-left ROI ->
      Visual panel presence check -> Skip if absent -> Deduplicate identical panels ->
      Preprocess + OCR -> Parse team & player eliminations -> Persist to Supabase PostgreSQL & Storage.
    """
    start_ts = time.perf_counter()
    db = SessionLocal()
    try:
        job = db.get(VideoJob, job_id)
        if not job:
            return

        job.processing_status = "Processing"
        job.error_message = None
        db.commit()
        broadcaster.emit_sync({"type": "elim_job_status", "job_id": job_id, "status": "Processing"})
        _log_elim_event(db, job_id, "started")

        video_path_str = str(local_video_path)
        meta = inspect_local_video(video_path_str)
        job.video_duration = meta.duration_sec
        job.video_resolution = meta.resolution
        db.commit()

        roi_dict = job.roi_config or settings.default_roi()
        roi_box = ROIBox(
            x=float(roi_dict.get("x", settings.elim_roi_x)),
            y=float(roi_dict.get("y", settings.elim_roi_y)),
            w=float(roi_dict.get("w", settings.elim_roi_w)),
            h=float(roi_dict.get("h", settings.elim_roi_h)),
        )

        cap = cv2.VideoCapture(video_path_str)
        if not cap.isOpened():
            raise RuntimeError(f"Unable to open uploaded video clip: {video_path_str}")

        ocr_engine = get_ocr_engine()
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        if fps <= 0 or fps > 240:
            fps = 30.0
        step_frames = max(1, int(round(fps * job.frame_interval_sec)))

        last_roi_dhash: str | None = None
        last_roi_gray: np.ndarray | None = None
        last_saved_signature: tuple | None = None

        frame_idx = 0
        try:
            while True:
                ret, frame_bgr = cap.read()
                if not ret or frame_bgr is None:
                    break

                if frame_idx % step_frames == 0:
                    ts_sec = float(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
                    if ts_sec <= 0 and frame_idx > 0:
                        ts_sec = frame_idx / fps
                    ts_sec = round(ts_sec, 3)

                    job.total_frames_processed += 1

                    # 1. Crop exclusively the configured upper-left ROI
                    roi_bgr = crop_roi(frame_bgr, roi_box)

                    # 2. Computer-vision panel presence check before OCR
                    vis = detect_elim_panel_visual(roi_bgr)
                    if not vis.is_visible:
                        if job.video_duration and job.video_duration > 0:
                            job.progress_pct = round(min(99.0, (ts_sec / job.video_duration) * 100.0), 1)
                        db.commit()
                        frame_idx += 1
                        continue

                    # 3. Check visual ROI deduplication against previous visible panel
                    roi_dhash = compute_dhash(roi_bgr)
                    curr_roi_gray = cv2.resize(cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY), (160, 120))
                    roi_diff = (
                        float(np.mean(cv2.absdiff(last_roi_gray, curr_roi_gray)) / 255.0)
                        if last_roi_gray is not None
                        else 1.0
                    )

                    if (
                        last_roi_dhash is not None
                        and hamming_distance_hex(last_roi_dhash, roi_dhash) == 0
                        and roi_diff < 0.0015
                    ):
                        job.duplicate_observations_prevented += 1
                        if job.video_duration and job.video_duration > 0:
                            job.progress_pct = round(min(99.0, (ts_sec / job.video_duration) * 100.0), 1)
                        db.commit()
                        frame_idx += 1
                        continue

                    # 4. Preprocess ROI & run OCR strictly on cropped panel
                    preprocessed = preprocess_panel_roi(roi_bgr)
                    blocks = ocr_engine.read_frame(preprocessed)
                    parsed = parse_elim_panel(blocks, panel_width=float(preprocessed.shape[1]))
                    if parsed.panel_valid:
                        panel_bounds = find_panel_x_bounds(preprocessed)
                        parsed = supplement_row_eliminations(
                            parsed, preprocessed, blocks, ocr_engine, panel_bounds
                        )

                    if not parsed.panel_valid:
                        _log_elim_event(
                            db,
                            job_id,
                            "panel_unparsed",
                            frame_number=frame_idx,
                            video_timestamp=ts_sec,
                        )
                        frame_idx += 1
                        continue

                    # 5. Semantic deduplication (prevent duplicate identical observation inserts)
                    signature = (
                        parsed.team_name,
                        parsed.team_eliminations,
                        tuple((p.player_name, p.individual_eliminations) for p in parsed.players),
                    )
                    if signature == last_saved_signature:
                        job.duplicate_observations_prevented += 1
                        last_roi_dhash = roi_dhash
                        last_roi_gray = curr_roi_gray
                        db.commit()
                        frame_idx += 1
                        continue

                    # 6. Encode cropped ROI image & store in Supabase Storage (or local fallback)
                    ok, enc = cv2.imencode(".jpg", roi_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                    if not ok:
                        raise RuntimeError("Failed to encode cropped elimination panel image")
                    cropped_path = store_panel_crop(job_id, frame_idx, enc.tobytes())

                    # 7. Persist ScoreObservation + PlayerObservations atomically
                    obs = ScoreObservation(
                        video_job_id=job_id,
                        video_timestamp=ts_sec,
                        frame_number=frame_idx,
                        team_name=parsed.team_name,
                        team_eliminations=parsed.team_eliminations,
                        panel_detected=True,
                        overall_confidence=parsed.overall_confidence,
                        raw_ocr_output={
                            "engine": ocr_engine.name,
                            "visual_confidence": vis.confidence,
                            "visual_signals": vis.signals,
                            "raw_lines": parsed.raw_lines,
                            "blocks": [b.to_dict() for b in blocks],
                        },
                        cropped_image_path=cropped_path,
                        roi_hash=roi_dhash,
                    )
                    db.add(obs)
                    try:
                        db.flush()
                    except IntegrityError:
                        db.rollback()
                        job = db.get(VideoJob, job_id)
                        job.duplicate_observations_prevented += 1
                        db.commit()
                        frame_idx += 1
                        continue

                    unreadable_in_frame = 0
                    for p in parsed.players:
                        if p.needs_review:
                            unreadable_in_frame += 1
                        db.add(
                            PlayerObservation(
                                observation_id=obs.id,
                                video_job_id=job_id,
                                player_name=p.player_name,
                                individual_eliminations=p.individual_eliminations,
                                player_name_confidence=p.player_name_confidence,
                                elimination_confidence=p.elimination_confidence,
                                raw_player_text=p.raw_player_text,
                                needs_review=p.needs_review,
                            )
                        )

                    job.total_panels_detected += 1
                    job.unreadable_player_names_count += unreadable_in_frame
                    if job.video_duration and job.video_duration > 0:
                        job.progress_pct = round(min(99.0, (ts_sec / job.video_duration) * 100.0), 1)
                    db.commit()

                    last_saved_signature = signature
                    last_roi_dhash = roi_dhash
                    last_roi_gray = curr_roi_gray

                    _log_elim_event(
                        db,
                        job_id,
                        "extracted",
                        frame_number=frame_idx,
                        video_timestamp=ts_sec,
                    )
                    broadcaster.emit_sync(
                        {
                            "type": "elim_job_progress",
                            "job_id": job_id,
                            "progress_pct": job.progress_pct,
                            "total_panels_detected": job.total_panels_detected,
                        }
                    )

                frame_idx += 1
        finally:
            cap.release()

        job.processing_status = "Completed"
        job.progress_pct = 100.0
        job.completed_at = utcnow()
        job.processing_duration_sec = round(time.perf_counter() - start_ts, 3)
        db.commit()
        _log_elim_event(db, job_id, "completed")
        broadcaster.emit_sync({"type": "elim_job_status", "job_id": job_id, "status": "Completed"})
    except Exception as exc:
        try:
            db.rollback()
            job = db.get(VideoJob, job_id)
            if job:
                job.processing_status = "Failed"
                job.error_message = str(exc)
                job.processing_duration_sec = round(time.perf_counter() - start_ts, 3)
                db.commit()
                _log_elim_event(db, job_id, "failed", error_details=str(exc))
        except Exception:
            # Database itself unreachable (e.g. Supabase PostgreSQL connection failure)
            pass
        broadcaster.emit_sync({"type": "elim_job_status", "job_id": job_id, "status": "Failed", "error": str(exc)})
    finally:
        db.close()
