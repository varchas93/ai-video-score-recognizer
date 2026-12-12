-- Migration 001 (UP): PUBG/BGMI Upper-Left Elimination Panel Recognition Tables for Supabase PostgreSQL
-- Apply via Supabase SQL Editor or psql before running in production.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS video_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_filename VARCHAR(255) NOT NULL,
    storage_path VARCHAR(1024),
    source_type VARCHAR(32) NOT NULL DEFAULT 'upload',
    video_duration DOUBLE PRECISION,
    video_resolution VARCHAR(64),
    processing_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    progress_pct DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    frame_interval_sec DOUBLE PRECISION NOT NULL DEFAULT 1.5,
    roi_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_frames_processed INTEGER NOT NULL DEFAULT 0,
    total_panels_detected INTEGER NOT NULL DEFAULT 0,
    duplicate_observations_prevented INTEGER NOT NULL DEFAULT 0,
    unreadable_player_names_count INTEGER NOT NULL DEFAULT 0,
    processing_duration_sec DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS ix_video_jobs_status ON video_jobs (processing_status);
CREATE INDEX IF NOT EXISTS ix_video_jobs_created_at ON video_jobs (created_at DESC);

CREATE TABLE IF NOT EXISTS score_observations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_job_id UUID NOT NULL REFERENCES video_jobs(id) ON DELETE CASCADE,
    video_timestamp DOUBLE PRECISION NOT NULL,
    frame_number INTEGER NOT NULL,
    team_name VARCHAR(128),
    team_eliminations INTEGER,
    panel_detected BOOLEAN NOT NULL DEFAULT TRUE,
    overall_confidence DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    raw_ocr_output JSONB NOT NULL DEFAULT '{}'::jsonb,
    cropped_image_path VARCHAR(1024),
    roi_hash VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_score_obs_job_frame UNIQUE (video_job_id, frame_number),
    CONSTRAINT uq_score_obs_job_timestamp UNIQUE (video_job_id, video_timestamp)
);

CREATE INDEX IF NOT EXISTS ix_score_observations_job_ts ON score_observations (video_job_id, video_timestamp);

CREATE TABLE IF NOT EXISTS player_observations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    observation_id UUID NOT NULL REFERENCES score_observations(id) ON DELETE CASCADE,
    video_job_id UUID NOT NULL REFERENCES video_jobs(id) ON DELETE CASCADE,
    player_name VARCHAR(128) NOT NULL,
    individual_eliminations INTEGER,
    player_name_confidence DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    elimination_confidence DOUBLE PRECISION,
    raw_player_text VARCHAR(255) NOT NULL,
    needs_review BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_player_observations_job ON player_observations (video_job_id);
CREATE INDEX IF NOT EXISTS ix_player_observations_obs ON player_observations (observation_id);
CREATE INDEX IF NOT EXISTS ix_player_observations_name ON player_observations (player_name);

CREATE TABLE IF NOT EXISTS recognition_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_job_id UUID NOT NULL REFERENCES video_jobs(id) ON DELETE CASCADE,
    frame_number INTEGER,
    video_timestamp DOUBLE PRECISION,
    processing_status VARCHAR(64) NOT NULL,
    error_details TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_recognition_logs_job ON recognition_logs (video_job_id, created_at DESC);
