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
