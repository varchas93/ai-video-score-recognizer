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
