from datetime import datetime
from pydantic import BaseModel, Field


class VideoSourceCreate(BaseModel):
    title: str | None = None
    source_url: str | None = None
    local_path: str | None = None
    source_type: str = "recorded"
    game: str = "BGMI/PUBG"
    tournament_name: str | None = None
    match_number: int | None = None
    frame_interval_sec: float = Field(default=1.0, ge=0.25, le=30.0)


class VideoSourceOut(BaseModel):
    id: int
    title: str
    source_url: str | None
    local_path: str | None
    source_type: str
    game: str
    tournament_name: str | None
    match_number: int | None
    status: str
    progress_pct: float
    duration_sec: float | None
    fps: float | None
    resolution: str | None
    frame_interval_sec: float
    last_processed_sec: float
    frames_extracted_count: int
    scoreboard_frames_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExtractedFrameOut(BaseModel):
    id: int
    video_source_id: int
    timestamp_sec: float
    frame_index: int
    image_url: str
    width: int
    height: int
    is_scoreboard: bool
    layout_type: str | None
    detector_score: float
    scene_diff_score: float
    phash: str | None
    is_duplicate: bool
    created_at: datetime


class OCRResultOut(BaseModel):
    id: int
    frame_id: int
    engine_name: str
    raw_text: str
    blocks_json: list[dict]
    avg_confidence: float
    created_at: datetime

    model_config = {"from_attributes": True}


class PlayerStatisticOut(BaseModel):
    id: int
    video_source_id: int
    match_id: int | None
    frame_id: int
    player_id: int | None
    team_id: int | None
    raw_player_name: str
    raw_team_name: str | None
    player_name: str
    team_name: str | None
    kills: int | None
    damage: int | None
    assists: int | None
    placement: int | None
    survival_time: str | None
    match_number: int | None
    tournament_name: str | None
    timestamp_sec: float
    confidence_score: float
    confidence_tier: str
    field_confidences: dict
    is_corrected: bool
    is_duplicate_observation: bool
    possible_spelling_variant_of: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PlayerStatisticCorrection(BaseModel):
    player_name: str | None = None
    team_name: str | None = None
    kills: int | None = None
    damage: int | None = None
    assists: int | None = None
    placement: int | None = None
    survival_time: str | None = None
    match_number: int | None = None
    note: str | None = None


class RecognitionHistoryOut(BaseModel):
    id: int
    statistic_id: int
    action: str
    previous_values: dict
    new_values: dict
    actor: str
    note: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProcessingLogOut(BaseModel):
    id: int
    video_source_id: int
    level: str
    stage: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DashboardSummary(BaseModel):
    total_videos: int
    processing_videos: int
    completed_videos: int
    failed_videos: int
    paused_videos: int
    pending_videos: int
    total_players_recognised: int
    total_teams_recognised: int
    total_statistics_extracted: int
    total_scoreboard_frames: int
    confidence_breakdown: dict[str, int]


# ---------------------------------------------------------------------------
# PUBG/BGMI Elimination Panel & Supabase Schemas
# ---------------------------------------------------------------------------


class ROIConfig(BaseModel):
    x: float = Field(default=0.012, ge=0.0, le=0.95)
    y: float = Field(default=0.040, ge=0.0, le=0.95)
    w: float = Field(default=0.165, ge=0.05, le=1.0)
    h: float = Field(default=0.220, ge=0.05, le=1.0)


class SupabaseStatusOut(BaseModel):
    database_connected: bool
    database_backend: str
    database_error: str | None
    storage_configured: bool
    storage_connected: bool
    storage_bucket: str
    storage_error: str | None
    require_supabase: bool


class PlayerObservationOut(BaseModel):
    id: str
    observation_id: str
    video_job_id: str
    player_name: str
    individual_eliminations: int | None
    player_name_confidence: float
    elimination_confidence: float | None
    raw_player_text: str
    needs_review: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ScoreObservationOut(BaseModel):
    id: str
    video_job_id: str
    video_timestamp: float
    frame_number: int
    team_name: str | None
    team_eliminations: int | None
    panel_detected: bool
    overall_confidence: float
    raw_ocr_output: dict
    cropped_image_path: str | None
    cropped_image_url: str | None = None
    created_at: datetime
    players: list[PlayerObservationOut] = []

    model_config = {"from_attributes": True}


class VideoJobOut(BaseModel):
    id: str
    video_filename: str
    storage_path: str | None
    source_type: str
    video_duration: float | None
    video_resolution: str | None
    processing_status: str
    progress_pct: float
    frame_interval_sec: float
    roi_config: dict
    total_frames_processed: int
    total_panels_detected: int
    duplicate_observations_prevented: int
    unreadable_player_names_count: int
    processing_duration_sec: float | None
    created_at: datetime
    completed_at: datetime | None
    error_message: str | None
    total_player_records: int = 0

    model_config = {"from_attributes": True}


class RecognitionLogOut(BaseModel):
    id: str
    video_job_id: str
    frame_number: int | None
    video_timestamp: float | None
    processing_status: str
    error_details: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class JobPerformanceSummary(BaseModel):
    video_job_id: str
    video_filename: str
    processing_status: str
    total_frames_processed: int
    total_panels_detected: int
    total_player_records_extracted: int
    unreadable_player_names: int
    duplicate_observations_prevented: int
    processing_duration_sec: float | None
    unique_players: list[str]
