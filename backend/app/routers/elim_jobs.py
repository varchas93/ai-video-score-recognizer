import csv
import io
from pathlib import Path
import uuid
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import check_db_connection, get_db
from app.models import PlayerObservation, RecognitionLog, ScoreObservation, VideoJob
from app.pipeline.elim_processor import process_elim_video_job
from app.pipeline.sample_generator import generate_sample_elim_panel_video
from app.schemas import (
    JobPerformanceSummary,
    PlayerObservationOut,
    RecognitionLogOut,
    ScoreObservationOut,
    SupabaseStatusOut,
    VideoJobOut,
)
from app.services.supabase_client import (
    SupabaseServiceError,
    check_supabase_storage,
    fetch_panel_crop_bytes,
    store_video_clip,
)

router = APIRouter(prefix="/api/elim", tags=["elimination-panel"])


def _job_to_out(db: Session, job: VideoJob) -> VideoJobOut:
    player_count = (
        db.query(func.count(PlayerObservation.id))
        .filter(PlayerObservation.video_job_id == job.id)
        .scalar()
        or 0
    )
    return VideoJobOut(
        id=job.id,
        video_filename=job.video_filename,
        storage_path=job.storage_path,
        source_type=job.source_type,
        video_duration=job.video_duration,
        video_resolution=job.video_resolution,
        processing_status=job.processing_status,
        progress_pct=job.progress_pct,
        frame_interval_sec=job.frame_interval_sec,
        roi_config=job.roi_config or settings.default_roi(),
        total_frames_processed=job.total_frames_processed,
        total_panels_detected=job.total_panels_detected,
        duplicate_observations_prevented=job.duplicate_observations_prevented,
        unreadable_player_names_count=job.unreadable_player_names_count,
        processing_duration_sec=job.processing_duration_sec,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        total_player_records=player_count,
    )


def _obs_to_out(obs: ScoreObservation) -> ScoreObservationOut:
    return ScoreObservationOut(
        id=obs.id,
        video_job_id=obs.video_job_id,
        video_timestamp=obs.video_timestamp,
        frame_number=obs.frame_number,
        team_name=obs.team_name,
        team_eliminations=obs.team_eliminations,
        panel_detected=obs.panel_detected,
        overall_confidence=obs.overall_confidence,
        raw_ocr_output=obs.raw_ocr_output or {},
        cropped_image_path=obs.cropped_image_path,
        cropped_image_url=f"/api/elim/observations/{obs.id}/image" if obs.cropped_image_path else None,
        created_at=obs.created_at,
        players=[PlayerObservationOut.model_validate(p) for p in obs.players],
    )


@router.get("/supabase-status", response_model=SupabaseStatusOut)
def get_supabase_status() -> SupabaseStatusOut:
    db_ok, db_err = check_db_connection()
    storage_ok, storage_err = check_supabase_storage()
    return SupabaseStatusOut(
        database_connected=db_ok,
        database_backend="supabase_postgresql" if settings.is_postgres else "sqlite_local",
        database_error=db_err,
        storage_configured=settings.has_supabase_storage,
        storage_connected=storage_ok,
        storage_bucket=settings.supabase_storage_bucket,
        storage_error=storage_err,
        require_supabase=settings.require_supabase,
    )


@router.post("/jobs/upload", response_model=VideoJobOut)
async def upload_elim_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    frame_interval_sec: float = Form(default=1.5, ge=0.25, le=15.0),
    roi_x: float = Form(default=settings.elim_roi_x, ge=0.0, le=0.95),
    roi_y: float = Form(default=settings.elim_roi_y, ge=0.0, le=0.95),
    roi_w: float = Form(default=settings.elim_roi_w, ge=0.05, le=1.0),
    roi_h: float = Form(default=settings.elim_roi_h, ge=0.05, le=1.0),
    auto_start: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> VideoJobOut:
    db_ok, db_err = check_db_connection()
    if not db_ok:
        raise HTTPException(
            status_code=503,
            detail=f"Database connection failed (Supabase PostgreSQL unreachable): {db_err}",
        )

    filename = Path(file.filename or "clip.mp4").name
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video file is empty")

    job_id = str(uuid.uuid4())
    try:
        storage_path, local_path = store_video_clip(job_id, filename, file_bytes)
    except SupabaseServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    job = VideoJob(
        id=job_id,
        video_filename=filename,
        storage_path=storage_path,
        source_type="upload",
        processing_status="Pending",
        frame_interval_sec=frame_interval_sec,
        roi_config={"x": roi_x, "y": roi_y, "w": roi_w, "h": roi_h},
    )
    try:
        db.add(job)
        db.commit()
        db.refresh(job)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=f"Failed to persist video_jobs record to database: {exc}",
        ) from exc

    if auto_start:
        background_tasks.add_task(process_elim_video_job, job.id, str(local_path))

    return _job_to_out(db, job)


@router.post("/jobs/demo-sample", response_model=VideoJobOut)
def run_elim_demo_sample(
    background_tasks: BackgroundTasks,
    frame_interval_sec: float = Query(default=0.5, ge=0.25, le=10.0),
    auto_start: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> VideoJobOut:
    sample_path = generate_sample_elim_panel_video()
    job_id = str(uuid.uuid4())
    try:
        storage_path, local_path = store_video_clip(
            job_id,
            sample_path.name,
            sample_path.read_bytes(),
        )
    except SupabaseServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    job = VideoJob(
        id=job_id,
        video_filename=sample_path.name,
        storage_path=storage_path,
        source_type="demo_sample",
        processing_status="Pending",
        frame_interval_sec=frame_interval_sec,
        roi_config=settings.default_roi(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    if auto_start:
        background_tasks.add_task(process_elim_video_job, job.id, str(local_path))

    return _job_to_out(db, job)


@router.get("/jobs", response_model=list[VideoJobOut])
def list_elim_jobs(db: Session = Depends(get_db)) -> list[VideoJobOut]:
    jobs = db.query(VideoJob).order_by(VideoJob.created_at.desc()).all()
    return [_job_to_out(db, j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=VideoJobOut)
def get_elim_job(job_id: str, db: Session = Depends(get_db)) -> VideoJobOut:
    job = db.get(VideoJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Video job not found")
    return _job_to_out(db, job)


@router.get("/jobs/{job_id}/performance", response_model=JobPerformanceSummary)
def get_elim_job_performance(job_id: str, db: Session = Depends(get_db)) -> JobPerformanceSummary:
    job = db.get(VideoJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Video job not found")

    players = (
        db.query(PlayerObservation)
        .filter(PlayerObservation.video_job_id == job_id)
        .all()
    )
    unique_names = sorted({p.player_name for p in players})
    return JobPerformanceSummary(
        video_job_id=job.id,
        video_filename=job.video_filename,
        processing_status=job.processing_status,
        total_frames_processed=job.total_frames_processed,
        total_panels_detected=job.total_panels_detected,
        total_player_records_extracted=len(players),
        unreadable_player_names=job.unreadable_player_names_count,
        duplicate_observations_prevented=job.duplicate_observations_prevented,
        processing_duration_sec=job.processing_duration_sec,
        unique_players=unique_names,
    )


@router.get("/jobs/{job_id}/observations", response_model=list[ScoreObservationOut])
def list_job_observations(
    job_id: str,
    player_search: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ScoreObservationOut]:
    obs_list = (
        db.query(ScoreObservation)
        .options(joinedload(ScoreObservation.players))
        .filter(ScoreObservation.video_job_id == job_id)
        .order_by(ScoreObservation.video_timestamp.asc(), ScoreObservation.frame_number.asc())
        .all()
    )
    results = [_obs_to_out(o) for o in obs_list]
    if player_search:
        term = player_search.strip().lower()
        filtered: list[ScoreObservationOut] = []
        for o in results:
            matching_players = [
                p for p in o.players
                if term in p.player_name.lower() or (o.team_name and term in o.team_name.lower())
            ]
            if matching_players:
                o.players = matching_players
                filtered.append(o)
        return filtered
    return results


@router.get("/observations", response_model=list[ScoreObservationOut])
def list_all_observations(
    video_job_id: str | None = Query(default=None),
    player_search: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ScoreObservationOut]:
    q = (
        db.query(ScoreObservation)
        .options(joinedload(ScoreObservation.players))
    )
    if video_job_id:
        q = q.filter(ScoreObservation.video_job_id == video_job_id)
    obs_list = q.order_by(ScoreObservation.created_at.desc(), ScoreObservation.video_timestamp.asc()).limit(400).all()

    results = [_obs_to_out(o) for o in obs_list]
    if player_search:
        term = player_search.strip().lower()
        filtered: list[ScoreObservationOut] = []
        for o in results:
            matching_players = [
                p for p in o.players
                if term in p.player_name.lower() or (o.team_name and term in o.team_name.lower())
            ]
            if matching_players:
                o.players = matching_players
                filtered.append(o)
        return filtered
    return results


@router.get("/observations/{obs_id}/image")
def get_observation_crop_image(obs_id: str, db: Session = Depends(get_db)):
    obs = db.get(ScoreObservation, obs_id)
    if not obs or not obs.cropped_image_path:
        raise HTTPException(status_code=404, detail="Cropped panel image not found")
    try:
        img_bytes = fetch_panel_crop_bytes(obs.cropped_image_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(content=img_bytes, media_type="image/jpeg")


@router.get("/jobs/{job_id}/logs", response_model=list[RecognitionLogOut])
def list_job_logs(job_id: str, db: Session = Depends(get_db)) -> list[RecognitionLog]:
    return (
        db.query(RecognitionLog)
        .filter(RecognitionLog.video_job_id == job_id)
        .order_by(RecognitionLog.created_at.desc())
        .limit(200)
        .all()
    )


@router.get("/export")
def export_elim_observations(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    video_job_id: str | None = Query(default=None),
    player_search: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = (
        db.query(PlayerObservation, ScoreObservation, VideoJob)
        .join(ScoreObservation, PlayerObservation.observation_id == ScoreObservation.id)
        .join(VideoJob, ScoreObservation.video_job_id == VideoJob.id)
    )
    if video_job_id:
        q = q.filter(ScoreObservation.video_job_id == video_job_id)
    if player_search:
        term = f"%{player_search.strip()}%"
        q = q.filter(
            (PlayerObservation.player_name.ilike(term))
            | (ScoreObservation.team_name.ilike(term))
        )

    records = q.order_by(
        VideoJob.created_at.desc(),
        ScoreObservation.video_timestamp.asc(),
        PlayerObservation.created_at.asc(),
    ).all()

    headers = [
        "Video Job ID",
        "Video Filename",
        "Video Timestamp (s)",
        "Frame Number",
        "Team",
        "Team Eliminations",
        "Player",
        "Individual Eliminations",
        "Player Name Confidence (%)",
        "Elimination Confidence (%)",
        "Needs Review",
        "Raw OCR Text",
    ]

    data_rows = [
        [
            job.id,
            job.video_filename,
            obs.video_timestamp,
            obs.frame_number,
            obs.team_name or "",
            obs.team_eliminations,
            p.player_name,
            p.individual_eliminations,
            round(p.player_name_confidence * 100, 1),
            round(p.elimination_confidence * 100, 1) if p.elimination_confidence is not None else "",
            "Yes" if p.needs_review else "No",
            p.raw_player_text,
        ]
        for p, obs, job in records
    ]

    if format == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Elimination Observations"
        ws.append(headers)
        for dr in data_rows:
            ws.append(dr)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="bgmi_elimination_observations.xlsx"'},
        )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(data_rows)
    return StreamingResponse(
        io.BytesIO(csv_buf.getvalue().encode("utf-8-sig")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="bgmi_elimination_observations.csv"'},
    )
