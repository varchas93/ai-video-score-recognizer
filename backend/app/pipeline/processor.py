import asyncio
from pathlib import Path
import threading
import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import (
    ExtractedFrame,
    Match,
    OCRResult,
    PlayerStatistic,
    ProcessingLog,
    RecognitionHistory,
    VideoSource,
    VideoStatus,
)
from app.pipeline.bgmi_parser import parse_bgmi_scoreboard
from app.pipeline.entity_matcher import (
    get_or_create_team,
    get_or_create_tournament,
    is_duplicate_stat_observation,
    resolve_player_without_automerging,
)
from app.pipeline.ocr_engine import get_ocr_engine
from app.pipeline.scoreboard_detector import ScoreboardDetector
from app.pipeline.video_ingestor import (
    hamming_distance_hex,
    inspect_local_video,
    iter_sampled_frames,
    resolve_youtube_source,
)


class EventBroadcaster:
    """Thread-safe WebSocket broadcaster for live job progress updates."""

    def __init__(self) -> None:
        self._connections: set = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws) -> None:
        self._connections.discard(ws)

    def emit_sync(self, payload: dict) -> None:
        if not self._loop or not self._connections:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(payload), self._loop)

    async def _broadcast(self, payload: dict) -> None:
        dead = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)


broadcaster = EventBroadcaster()


class JobController:
    """Tracks cooperative pause/stop flags and running worker threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pause_flags: dict[int, threading.Event] = {}
        self._stop_flags: dict[int, threading.Event] = {}
        self._threads: dict[int, threading.Thread] = {}

    def start(self, video_id: int) -> None:
        with self._lock:
            existing = self._threads.get(video_id)
            if existing and existing.is_alive():
                return
            pause_ev = threading.Event()
            stop_ev = threading.Event()
            self._pause_flags[video_id] = pause_ev
            self._stop_flags[video_id] = stop_ev
            t = threading.Thread(target=_run_video_job, args=(video_id, pause_ev, stop_ev), daemon=True)
            self._threads[video_id] = t
            t.start()

    def request_pause(self, video_id: int) -> None:
        with self._lock:
            ev = self._pause_flags.get(video_id)
            if ev:
                ev.set()

    def request_stop(self, video_id: int) -> None:
        with self._lock:
            ev = self._stop_flags.get(video_id)
            if ev:
                ev.set()


job_controller = JobController()


def _log(db: Session, video_id: int, stage: str, message: str, level: str = "INFO") -> None:
    entry = ProcessingLog(video_source_id=video_id, stage=stage, message=message, level=level)
    db.add(entry)
    db.commit()
    broadcaster.emit_sync(
        {
            "type": "log",
            "video_source_id": video_id,
            "stage": stage,
            "level": level,
            "message": message,
        }
    )


def _run_video_job(video_id: int, pause_ev: threading.Event, stop_ev: threading.Event) -> None:
    db = SessionLocal()
    try:
        video = db.get(VideoSource, video_id)
        if not video:
            return

        video.status = VideoStatus.PROCESSING.value
        video.error_message = None
        db.commit()
        broadcaster.emit_sync({"type": "video_status", "video_source_id": video_id, "status": video.status, "progress_pct": video.progress_pct})
        _log(db, video_id, "init", f"Starting processing for '{video.title}'")

        # 1. Resolve source path or stream URL
        playable_target: str | None = video.local_path
        if not playable_target and video.source_url:
            if video.source_type == "live":
                _log(db, video_id, "ingest", "Resolving live stream URL via yt-dlp")
                meta = resolve_youtube_source(video.source_url, video_id, download_recorded=False)
                video.title = video.title if video.title != "Untitled Video" else meta.title
                video.fps = meta.fps
                video.resolution = meta.resolution
                playable_target = meta.stream_url
            else:
                _log(db, video_id, "ingest", "Downloading/resolving recorded video via yt-dlp")
                meta = resolve_youtube_source(video.source_url, video_id, download_recorded=True)
                video.title = video.title if video.title != "Untitled Video" else meta.title
                video.duration_sec = meta.duration_sec
                video.fps = meta.fps
                video.resolution = meta.resolution
                video.local_path = meta.local_path
                playable_target = meta.local_path
            db.commit()
        elif playable_target and Path(playable_target).exists():
            meta = inspect_local_video(playable_target)
            video.duration_sec = meta.duration_sec
            video.fps = meta.fps
            video.resolution = meta.resolution
            db.commit()

        if not playable_target:
            raise RuntimeError("No playable video file or stream URL available")

        # Prepare tournament & match links
        tournament = get_or_create_tournament(db, video.tournament_name, video.game)
        match = (
            db.query(Match)
            .filter(Match.video_source_id == video_id)
            .first()
        )
        if not match:
            match = Match(
                tournament_id=tournament.id if tournament else None,
                video_source_id=video_id,
                match_number=video.match_number,
            )
            db.add(match)
            db.commit()

        detector = ScoreboardDetector()
        ocr_engine = get_ocr_engine()
        video_frames_dir = settings.frames_dir / f"video_{video_id}"
        video_frames_dir.mkdir(parents=True, exist_ok=True)

        last_scoreboard_phash: str | None = None
        last_scoreboard_gray: np.ndarray | None = None
        start_sec = float(video.last_processed_sec or 0.0)
        if start_sec > 0:
            _log(db, video_id, "resume", f"Resuming extraction from {start_sec:.2f}s")

        for ts_sec, frame_idx, frame_bgr, scene_diff, dhash in iter_sampled_frames(
            playable_target,
            interval_sec=video.frame_interval_sec,
            start_sec=start_sec,
            should_stop=lambda: pause_ev.is_set() or stop_ev.is_set(),
        ):
            visual_det = detector.detect_visual(frame_bgr)
            curr_sb_gray = cv2.resize(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY), (320, 180))
            sb_diff = (
                float(np.mean(cv2.absdiff(last_scoreboard_gray, curr_sb_gray)) / 255.0)
                if last_scoreboard_gray is not None
                else 1.0
            )

            # Skip only truly unchanged consecutive scoreboard frames (both low hash distance AND low pixel diff)
            is_dup_frame = (
                last_scoreboard_phash is not None
                and hamming_distance_hex(last_scoreboard_phash, dhash) <= settings.phash_hamming_threshold
                and sb_diff < 0.008
            )

            # Save extracted frame image only when visual candidate or significant scene change
            should_inspect = visual_det.is_scoreboard and not is_dup_frame
            frame_filename = f"frame_{frame_idx:06d}_{int(ts_sec * 1000):08d}.jpg"
            frame_path = video_frames_dir / frame_filename

            # Store periodic sample or candidate scoreboard frame
            if should_inspect or scene_diff >= settings.scene_diff_threshold or frame_idx == 0:
                cv2.imwrite(str(frame_path), frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
                h, w = frame_bgr.shape[:2]
                frame_rec = ExtractedFrame(
                    video_source_id=video_id,
                    timestamp_sec=ts_sec,
                    frame_index=frame_idx,
                    image_path=str(frame_path),
                    width=w,
                    height=h,
                    is_scoreboard=False,
                    layout_type=visual_det.layout_type,
                    detector_score=visual_det.detector_score,
                    scene_diff_score=scene_diff,
                    phash=dhash,
                    is_duplicate=is_dup_frame,
                )
                db.add(frame_rec)
                db.flush()
                video.frames_extracted_count += 1

                if should_inspect:
                    blocks = ocr_engine.read_frame(frame_bgr)
                    final_det = detector.confirm_with_ocr(visual_det, [b.text for b in blocks])
                    frame_rec.is_scoreboard = final_det.is_scoreboard
                    frame_rec.layout_type = final_det.layout_type
                    frame_rec.detector_score = final_det.detector_score

                    if final_det.is_scoreboard and blocks:
                        last_scoreboard_phash = dhash
                        last_scoreboard_gray = curr_sb_gray
                        video.scoreboard_frames_count += 1

                        avg_ocr_conf = round(sum(b.confidence for b in blocks) / len(blocks), 4)
                        raw_text = "\n".join(b.text for b in blocks)
                        ocr_rec = OCRResult(
                            frame_id=frame_rec.id,
                            engine_name=ocr_engine.name,
                            raw_text=raw_text,
                            blocks_json=[b.to_dict() for b in blocks],
                            avg_confidence=avg_ocr_conf,
                        )
                        db.add(ocr_rec)

                        parsed = parse_bgmi_scoreboard(blocks)
                        eff_tournament_name = parsed.tournament_name or video.tournament_name
                        eff_match_num = parsed.match_number or video.match_number
                        if eff_tournament_name and not tournament:
                            tournament = get_or_create_tournament(db, eff_tournament_name, video.game)
                            match.tournament_id = tournament.id
                        if eff_match_num and match.match_number is None:
                            match.match_number = eff_match_num

                        for row in parsed.rows:
                            is_dup_obs = is_duplicate_stat_observation(
                                db,
                                video_id,
                                row.raw_player_name,
                                row.raw_team_name,
                                row.kills,
                                row.damage,
                                row.placement,
                            )
                            team_obj = get_or_create_team(
                                db, row.raw_team_name, tournament.id if tournament else None
                            )
                            player_obj, variant_of = resolve_player_without_automerging(
                                db, row.raw_player_name, team_obj.id if team_obj else None
                            )

                            stat = PlayerStatistic(
                                video_source_id=video_id,
                                match_id=match.id,
                                frame_id=frame_rec.id,
                                player_id=player_obj.id,
                                team_id=team_obj.id if team_obj else None,
                                raw_player_name=row.raw_player_name,
                                raw_team_name=row.raw_team_name,
                                raw_ocr_payload={
                                    "engine": ocr_engine.name,
                                    "layout_type": final_det.layout_type,
                                    "blocks": row.raw_row_blocks,
                                },
                                player_name=row.raw_player_name,
                                team_name=row.raw_team_name,
                                kills=row.kills,
                                damage=row.damage,
                                assists=row.assists,
                                placement=row.placement,
                                survival_time=row.survival_time,
                                match_number=eff_match_num,
                                tournament_name=eff_tournament_name,
                                timestamp_sec=ts_sec,
                                confidence_score=row.confidence_score,
                                confidence_tier=row.confidence_tier,
                                field_confidences=row.field_confidences,
                                is_corrected=False,
                                is_duplicate_observation=is_dup_obs,
                                possible_spelling_variant_of=variant_of,
                            )
                            db.add(stat)
                            db.flush()

                            hist = RecognitionHistory(
                                statistic_id=stat.id,
                                action="flagged_duplicate" if is_dup_obs else "created",
                                previous_values={},
                                new_values={
                                    "player_name": stat.player_name,
                                    "team_name": stat.team_name,
                                    "kills": stat.kills,
                                    "damage": stat.damage,
                                    "assists": stat.assists,
                                    "placement": stat.placement,
                                    "survival_time": stat.survival_time,
                                },
                                actor="pipeline",
                                note=f"Extracted at {ts_sec:.2f}s ({final_det.layout_type})",
                            )
                            db.add(hist)

                        _log(
                            db,
                            video_id,
                            "ocr",
                            f"Scoreboard ({final_det.layout_type}) at {ts_sec:.2f}s: extracted {len(parsed.rows)} player rows",
                        )

            video.last_processed_sec = ts_sec
            if video.duration_sec and video.duration_sec > 0:
                video.progress_pct = round(min(99.0, (ts_sec / video.duration_sec) * 100.0), 1)
            db.commit()

            broadcaster.emit_sync(
                {
                    "type": "video_progress",
                    "video_source_id": video_id,
                    "status": video.status,
                    "progress_pct": video.progress_pct,
                    "last_processed_sec": ts_sec,
                    "frames_extracted_count": video.frames_extracted_count,
                    "scoreboard_frames_count": video.scoreboard_frames_count,
                }
            )

        if pause_ev.is_set():
            video.status = VideoStatus.PAUSED.value
            db.commit()
            _log(db, video_id, "control", f"Processing paused at {video.last_processed_sec:.2f}s")
        elif stop_ev.is_set():
            video.status = VideoStatus.PAUSED.value
            db.commit()
            _log(db, video_id, "control", f"Processing stopped by user at {video.last_processed_sec:.2f}s")
        else:
            video.status = VideoStatus.COMPLETED.value
            video.progress_pct = 100.0
            db.commit()
            _log(
                db,
                video_id,
                "complete",
                f"Completed: {video.frames_extracted_count} frames saved, {video.scoreboard_frames_count} scoreboards parsed",
            )

        broadcaster.emit_sync(
            {
                "type": "video_status",
                "video_source_id": video_id,
                "status": video.status,
                "progress_pct": video.progress_pct,
            }
        )
    except Exception as exc:
        db.rollback()
        video = db.get(VideoSource, video_id)
        if video:
            video.status = VideoStatus.FAILED.value
            video.error_message = str(exc)
            db.commit()
            _log(db, video_id, "error", f"Processing failed: {exc}", level="ERROR")
            broadcaster.emit_sync(
                {
                    "type": "video_status",
                    "video_source_id": video_id,
                    "status": video.status,
                    "error_message": str(exc),
                }
            )
    finally:
        db.close()
