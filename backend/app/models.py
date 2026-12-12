from datetime import datetime, timezone
from enum import Enum
import uuid
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class VideoStatus(str, Enum):
    PENDING = "Pending"
    PROCESSING = "Processing"
    COMPLETED = "Completed"
    FAILED = "Failed"
    PAUSED = "Paused"


class SourceType(str, Enum):
    RECORDED = "recorded"
    LIVE = "live"
    LOCAL = "local"


class ConfidenceTier(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNREADABLE = "unreadable"


class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    game: Mapped[str] = mapped_column(String(64), default="BGMI/PUBG", index=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    matches: Mapped[list["Match"]] = relationship(back_populates="tournament")
    teams: Mapped[list["Team"]] = relationship(back_populates="tournament")


class VideoSource(Base):
    __tablename__ = "video_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), default="Untitled Video")
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), default=SourceType.RECORDED.value)
    game: Mapped[str] = mapped_column(String(64), default="BGMI/PUBG")
    tournament_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    match_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(String(32), default=VideoStatus.PENDING.value, index=True)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frame_interval_sec: Mapped[float] = mapped_column(Float, default=1.0)
    last_processed_sec: Mapped[float] = mapped_column(Float, default=0.0)
    frames_extracted_count: Mapped[int] = mapped_column(Integer, default=0)
    scoreboard_frames_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    matches: Mapped[list["Match"]] = relationship(back_populates="video_source", cascade="all, delete-orphan")
    frames: Mapped[list["ExtractedFrame"]] = relationship(back_populates="video_source", cascade="all, delete-orphan")
    logs: Mapped[list["ProcessingLog"]] = relationship(back_populates="video_source", cascade="all, delete-orphan")


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tournament_id: Mapped[int | None] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    video_source_id: Mapped[int] = mapped_column(ForeignKey("video_sources.id", ondelete="CASCADE"), index=True)
    match_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    map_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tournament: Mapped[Tournament | None] = relationship(back_populates="matches")
    video_source: Mapped[VideoSource] = relationship(back_populates="matches")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tournament_id: Mapped[int | None] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    short_tag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    tournament: Mapped[Tournament | None] = relationship(back_populates="teams")
    players: Mapped[list["Player"]] = relationship(back_populates="team")


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    canonical_name: Mapped[str] = mapped_column(String(128), index=True)
    raw_aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    team: Mapped[Team | None] = relationship(back_populates="players")


class ExtractedFrame(Base):
    __tablename__ = "extracted_frames"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    video_source_id: Mapped[int] = mapped_column(ForeignKey("video_sources.id", ondelete="CASCADE"), index=True)
    timestamp_sec: Mapped[float] = mapped_column(Float, index=True)
    frame_index: Mapped[int] = mapped_column(Integer)
    image_path: Mapped[str] = mapped_column(String(1024))
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)

    is_scoreboard: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    layout_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detector_score: Mapped[float] = mapped_column(Float, default=0.0)
    scene_diff_score: Mapped[float] = mapped_column(Float, default=0.0)
    phash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    video_source: Mapped[VideoSource] = relationship(back_populates="frames")
    ocr_results: Mapped[list["OCRResult"]] = relationship(back_populates="frame", cascade="all, delete-orphan")


class OCRResult(Base):
    __tablename__ = "ocr_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    frame_id: Mapped[int] = mapped_column(ForeignKey("extracted_frames.id", ondelete="CASCADE"), index=True)
    engine_name: Mapped[str] = mapped_column(String(64), default="rapidocr")
    raw_text: Mapped[str] = mapped_column(Text, default="")
    blocks_json: Mapped[list[dict]] = mapped_column(JSON, default=list)
    avg_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    frame: Mapped[ExtractedFrame] = relationship(back_populates="ocr_results")


class PlayerStatistic(Base):
    """
    Append-only recognition observation table.
    Original OCR text and source/timestamp metadata are always preserved.
    """

    __tablename__ = "player_statistics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    video_source_id: Mapped[int] = mapped_column(ForeignKey("video_sources.id", ondelete="CASCADE"), index=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), nullable=True)
    frame_id: Mapped[int] = mapped_column(ForeignKey("extracted_frames.id", ondelete="CASCADE"), index=True)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"), nullable=True, index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True, index=True)

    # Immutable raw OCR extraction
    raw_player_name: Mapped[str] = mapped_column(String(128))
    raw_team_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_ocr_payload: Mapped[dict] = mapped_column(JSON, default=dict)

    # Active / manually corrected display values
    player_name: Mapped[str] = mapped_column(String(128), index=True)
    team_name: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    kills: Mapped[int | None] = mapped_column(Integer, nullable=True)
    damage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assists: Mapped[int | None] = mapped_column(Integer, nullable=True)
    placement: Mapped[int | None] = mapped_column(Integer, nullable=True)
    survival_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    match_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tournament_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timestamp_sec: Mapped[float] = mapped_column(Float, index=True)

    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    confidence_tier: Mapped[str] = mapped_column(String(32), default=ConfidenceTier.LOW.value, index=True)
    field_confidences: Mapped[dict] = mapped_column(JSON, default=dict)

    is_corrected: Mapped[bool] = mapped_column(Boolean, default=False)
    is_duplicate_observation: Mapped[bool] = mapped_column(Boolean, default=False)
    possible_spelling_variant_of: Mapped[str | None] = mapped_column(String(128), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    history: Mapped[list["RecognitionHistory"]] = relationship(
        back_populates="statistic", cascade="all, delete-orphan"
    )


class RecognitionHistory(Base):
    __tablename__ = "recognition_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    statistic_id: Mapped[int] = mapped_column(ForeignKey("player_statistics.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(64))
    previous_values: Mapped[dict] = mapped_column(JSON, default=dict)
    new_values: Mapped[dict] = mapped_column(JSON, default=dict)
    actor: Mapped[str] = mapped_column(String(64), default="system")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    statistic: Mapped[PlayerStatistic] = relationship(back_populates="history")


class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    video_source_id: Mapped[int] = mapped_column(ForeignKey("video_sources.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    stage: Mapped[str] = mapped_column(String(64), default="pipeline")
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    video_source: Mapped[VideoSource] = relationship(back_populates="logs")


# ---------------------------------------------------------------------------
# PUBG/BGMI Upper-Left Elimination Panel & Supabase Persistence Models (UUID)
# ---------------------------------------------------------------------------


class VideoJob(Base):
    __tablename__ = "video_jobs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    video_filename: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), default="upload")
    video_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    video_resolution: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processing_status: Mapped[str] = mapped_column(String(32), default="Pending", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    frame_interval_sec: Mapped[float] = mapped_column(Float, default=1.5)
    roi_config: Mapped[dict] = mapped_column(JSON, default=dict)

    total_frames_processed: Mapped[int] = mapped_column(Integer, default=0)
    total_panels_detected: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_observations_prevented: Mapped[int] = mapped_column(Integer, default=0)
    unreadable_player_names_count: Mapped[int] = mapped_column(Integer, default=0)
    processing_duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    score_observations: Mapped[list["ScoreObservation"]] = relationship(
        back_populates="video_job", cascade="all, delete-orphan"
    )
    player_observations: Mapped[list["PlayerObservation"]] = relationship(
        back_populates="video_job", cascade="all, delete-orphan"
    )
    recognition_logs: Mapped[list["RecognitionLog"]] = relationship(
        back_populates="video_job", cascade="all, delete-orphan"
    )


class ScoreObservation(Base):
    __tablename__ = "score_observations"
    __table_args__ = (
        UniqueConstraint("video_job_id", "frame_number", name="uq_score_obs_job_frame"),
        UniqueConstraint("video_job_id", "video_timestamp", name="uq_score_obs_job_timestamp"),
        Index("ix_score_observations_job_ts", "video_job_id", "video_timestamp"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    video_job_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("video_jobs.id", ondelete="CASCADE"), index=True
    )
    video_timestamp: Mapped[float] = mapped_column(Float)
    frame_number: Mapped[int] = mapped_column(Integer)
    team_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    team_eliminations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    panel_detected: Mapped[bool] = mapped_column(Boolean, default=True)
    overall_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    raw_ocr_output: Mapped[dict] = mapped_column(JSON, default=dict)
    cropped_image_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    roi_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    video_job: Mapped[VideoJob] = relationship(back_populates="score_observations")
    players: Mapped[list["PlayerObservation"]] = relationship(
        back_populates="observation", cascade="all, delete-orphan"
    )


class PlayerObservation(Base):
    __tablename__ = "player_observations"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    observation_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("score_observations.id", ondelete="CASCADE"), index=True
    )
    video_job_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("video_jobs.id", ondelete="CASCADE"), index=True
    )
    player_name: Mapped[str] = mapped_column(String(128), index=True)
    individual_eliminations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    player_name_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    elimination_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_player_text: Mapped[str] = mapped_column(String(255))
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    observation: Mapped[ScoreObservation] = relationship(back_populates="players")
    video_job: Mapped[VideoJob] = relationship(back_populates="player_observations")


class RecognitionLog(Base):
    __tablename__ = "recognition_logs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    video_job_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("video_jobs.id", ondelete="CASCADE"), index=True
    )
    frame_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    video_timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_status: Mapped[str] = mapped_column(String(64))
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    video_job: Mapped[VideoJob] = relationship(back_populates="recognition_logs")
