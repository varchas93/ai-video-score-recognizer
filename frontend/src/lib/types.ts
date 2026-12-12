export interface DashboardSummary {
  total_videos: number;
  processing_videos: number;
  completed_videos: number;
  failed_videos: number;
  paused_videos: number;
  pending_videos: number;
  total_players_recognised: number;
  total_teams_recognised: number;
  total_statistics_extracted: number;
  total_scoreboard_frames: number;
  confidence_breakdown: Record<string, number>;
}

export interface VideoSource {
  id: number;
  title: string;
  source_url: string | null;
  local_path: string | null;
  source_type: string;
  game: string;
  tournament_name: string | null;
  match_number: number | null;
  status: "Pending" | "Processing" | "Completed" | "Failed" | "Paused" | string;
  progress_pct: number;
  duration_sec: number | null;
  fps: number | null;
  resolution: string | null;
  frame_interval_sec: number;
  last_processed_sec: number;
  frames_extracted_count: number;
  scoreboard_frames_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExtractedFrame {
  id: number;
  video_source_id: number;
  timestamp_sec: number;
  frame_index: number;
  image_url: string;
  width: number;
  height: number;
  is_scoreboard: boolean;
  layout_type: string | null;
  detector_score: number;
  scene_diff_score: number;
  phash: string | null;
  is_duplicate: boolean;
  created_at: string;
}

export interface OCRBlock {
  text: string;
  confidence: number;
  bbox: number[][];
  x_center: number;
  y_center: number;
}

export interface OCRResult {
  id: number;
  frame_id: number;
  engine_name: string;
  raw_text: string;
  blocks_json: OCRBlock[];
  avg_confidence: number;
  created_at: string;
}

export interface PlayerStatistic {
  id: number;
  video_source_id: number;
  match_id: number | null;
  frame_id: number;
  player_id: number | null;
  team_id: number | null;
  raw_player_name: string;
  raw_team_name: string | null;
  player_name: string;
  team_name: string | null;
  kills: number | null;
  damage: number | null;
  assists: number | null;
  placement: number | null;
  survival_time: string | null;
  match_number: number | null;
  tournament_name: string | null;
  timestamp_sec: number;
  confidence_score: number;
  confidence_tier: "high" | "medium" | "low" | "unreadable" | string;
  field_confidences: Record<string, number>;
  is_corrected: boolean;
  is_duplicate_observation: boolean;
  possible_spelling_variant_of: string | null;
  created_at: string;
}

export interface RecognitionHistoryItem {
  id: number;
  statistic_id: number;
  action: string;
  previous_values: Record<string, unknown>;
  new_values: Record<string, unknown>;
  actor: string;
  note: string | null;
  created_at: string;
}

export interface ProcessingLogItem {
  id: number;
  video_source_id: number;
  level: string;
  stage: string;
  message: string;
  created_at: string;
}

export interface SupabaseStatus {
  database_connected: boolean;
  database_backend: string;
  database_error: string | null;
  storage_configured: boolean;
  storage_connected: boolean;
  storage_bucket: string;
  storage_error: string | null;
  require_supabase: boolean;
}

export interface PlayerObservation {
  id: string;
  observation_id: string;
  video_job_id: string;
  player_name: string;
  individual_eliminations: number | null;
  player_name_confidence: number;
  elimination_confidence: number | null;
  raw_player_text: string;
  needs_review: boolean;
  created_at: string;
}

export interface ScoreObservation {
  id: string;
  video_job_id: string;
  video_timestamp: number;
  frame_number: number;
  team_name: string | null;
  team_eliminations: number | null;
  panel_detected: boolean;
  overall_confidence: number;
  raw_ocr_output: {
    engine?: string;
    visual_confidence?: number;
    raw_lines?: string[];
    [key: string]: unknown;
  };
  cropped_image_path: string | null;
  cropped_image_url: string | null;
  created_at: string;
  players: PlayerObservation[];
}

export interface VideoJob {
  id: string;
  video_filename: string;
  storage_path: string | null;
  source_type: string;
  video_duration: number | null;
  video_resolution: string | null;
  processing_status: string;
  progress_pct: number;
  frame_interval_sec: number;
  roi_config: { x: number; y: number; w: number; h: number };
  total_frames_processed: number;
  total_panels_detected: number;
  duplicate_observations_prevented: number;
  unreadable_player_names_count: number;
  processing_duration_sec: number | null;
  created_at: string;
  completed_at: string | null;
  error_message: string | null;
  total_player_records: number;
}

export interface JobPerformanceSummary {
  video_job_id: string;
  video_filename: string;
  processing_status: string;
  total_frames_processed: number;
  total_panels_detected: number;
  total_player_records_extracted: number;
  unreadable_player_names: number;
  duplicate_observations_prevented: number;
  processing_duration_sec: number | null;
  unique_players: string[];
}

export interface ElimRecognitionLog {
  id: string;
  video_job_id: string;
  frame_number: number | null;
  video_timestamp: number | null;
  processing_status: string;
  error_details: string | null;
  created_at: string;
}
