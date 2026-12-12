from pathlib import Path
import shutil
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import ExtractedFrame, OCRResult, ProcessingLog, VideoSource, VideoStatus
from app.pipeline.processor import job_controller
from app.pipeline.sample_generator import generate_sample_bgmi_video
from app.schemas import (
    ExtractedFrameOut,
    OCRResultOut,
    ProcessingLogOut,
    VideoSourceCreate,
    VideoSourceOut,
)

router = APIRouter(prefix="/api/videos", tags=["videos"])


def _frame_to_out(frame: ExtractedFrame) -> ExtractedFrameOut:
    rel = Path(frame.image_path)
    try:
        rel_path = rel.resolve().relative_to(settings.frames_dir.resolve()).as_posix()
        image_url = f"/media/frames/{rel_path}"
    except ValueError:
        image_url = f"/media/frames/{rel.name}"
    return ExtractedFrameOut(
        id=frame.id,
        video_source_id=frame.video_source_id,
        timestamp_sec=frame.timestamp_sec,
        frame_index=frame.frame_index,
        image_url=image_url,
        width=frame.width,
        height=frame.height,
        is_scoreboard=frame.is_scoreboard,
        layout_type=frame.layout_type,
        detector_score=frame.detector_score,
        scene_diff_score=frame.scene_diff_score,
        phash=frame.phash,
        is_duplicate=frame.is_duplicate,
        created_at=frame.created_at,
    )


@router.get("", response_model=list[VideoSourceOut])
def list_videos(db: Session = Depends(get_db)) -> list[VideoSource]:
    return db.query(VideoSource).order_by(VideoSource.created_at.desc()).all()


@router.post("", response_model=VideoSourceOut)
def create_video(
    payload: VideoSourceCreate,
    auto_start: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> VideoSource:
    if not payload.source_url and not payload.local_path:
        raise HTTPException(status_code=400, detail="Provide either source_url or local_path")

    if payload.local_path and not Path(payload.local_path).exists():
        raise HTTPException(status_code=400, detail=f"Local video file not found: {payload.local_path}")

    video = VideoSource(
        title=payload.title or ("Live Stream" if payload.source_type == "live" else "Untitled Video"),
        source_url=payload.source_url,
        local_path=payload.local_path,
        source_type=payload.source_type,
        game=payload.game,
        tournament_name=payload.tournament_name,
        match_number=payload.match_number,
        frame_interval_sec=payload.frame_interval_sec,
        status=VideoStatus.PENDING.value,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    if auto_start:
        job_controller.start(video.id)

    return video


@router.post("/upload", response_model=VideoSourceOut)
def upload_video(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    tournament_name: str | None = Form(default=None),
    match_number: int | None = Form(default=None),
    frame_interval_sec: float = Form(default=1.0),
    auto_start: bool = Form(default=True),
    db: Session = Depends(get_db),
) -> VideoSource:
    safe_name = Path(file.filename or "upload.mp4").name
    dest = settings.videos_dir / safe_name
    counter = 1
    while dest.exists():
        dest = settings.videos_dir / f"{Path(safe_name).stem}_{counter}{Path(safe_name).suffix}"
        counter += 1

    with dest.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    video = VideoSource(
        title=title or Path(safe_name).stem,
        local_path=str(dest),
        source_type="local",
        game="BGMI/PUBG",
        tournament_name=tournament_name,
        match_number=match_number,
        frame_interval_sec=frame_interval_sec,
        status=VideoStatus.PENDING.value,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    if auto_start:
        job_controller.start(video.id)
    return video


@router.post("/demo-sample", response_model=VideoSourceOut)
def create_demo_sample_video(
    auto_start: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> VideoSource:
    sample_path = generate_sample_bgmi_video("sample_bgmi_match1.mp4")
    video = VideoSource(
        title="BGIS 2026 Grand Finals - Match 1 (Sample)",
        local_path=str(sample_path),
        source_type="local",
        game="BGMI/PUBG",
        tournament_name="BGIS 2026 Grand Finals",
        match_number=1,
        frame_interval_sec=0.5,
        status=VideoStatus.PENDING.value,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    if auto_start:
        job_controller.start(video.id)
    return video


@router.get("/{video_id}", response_model=VideoSourceOut)
def get_video(video_id: int, db: Session = Depends(get_db)) -> VideoSource:
    video = db.get(VideoSource, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video source not found")
    return video


@router.post("/{video_id}/start", response_model=VideoSourceOut)
def start_or_resume_video(video_id: int, db: Session = Depends(get_db)) -> VideoSource:
    video = db.get(VideoSource, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video source not found")
    if video.status == VideoStatus.COMPLETED.value:
        video.last_processed_sec = 0.0
        video.progress_pct = 0.0
        db.commit()
    job_controller.start(video_id)
    db.refresh(video)
    return video


@router.post("/{video_id}/pause", response_model=VideoSourceOut)
def pause_video(video_id: int, db: Session = Depends(get_db)) -> VideoSource:
    video = db.get(VideoSource, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video source not found")
    job_controller.request_pause(video_id)
    return video


@router.post("/{video_id}/stop", response_model=VideoSourceOut)
def stop_video(video_id: int, db: Session = Depends(get_db)) -> VideoSource:
    video = db.get(VideoSource, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video source not found")
    job_controller.request_stop(video_id)
    return video


@router.delete("/{video_id}")
def delete_video(video_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    video = db.get(VideoSource, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video source not found")
    job_controller.request_stop(video_id)
    db.delete(video)
    db.commit()
    return {"status": "deleted"}


@router.get("/{video_id}/frames", response_model=list[ExtractedFrameOut])
def list_video_frames(
    video_id: int,
    scoreboard_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[ExtractedFrameOut]:
    query = db.query(ExtractedFrame).filter(ExtractedFrame.video_source_id == video_id)
    if scoreboard_only:
        query = query.filter(ExtractedFrame.is_scoreboard.is_(True))
    frames = query.order_by(ExtractedFrame.timestamp_sec.asc()).all()
    return [_frame_to_out(f) for f in frames]


@router.get("/frames/{frame_id}/ocr", response_model=list[OCRResultOut])
def get_frame_ocr(frame_id: int, db: Session = Depends(get_db)) -> list[OCRResult]:
    return db.query(OCRResult).filter(OCRResult.frame_id == frame_id).all()


@router.get("/{video_id}/logs", response_model=list[ProcessingLogOut])
def get_video_logs(video_id: int, db: Session = Depends(get_db)) -> list[ProcessingLog]:
    return (
        db.query(ProcessingLog)
        .filter(ProcessingLog.video_source_id == video_id)
        .order_by(ProcessingLog.created_at.desc())
        .limit(200)
        .all()
    )
