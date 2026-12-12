-- Migration 001 (DOWN): Reversible teardown for elimination panel recognition tables

DROP TABLE IF EXISTS recognition_logs CASCADE;
DROP TABLE IF EXISTS player_observations CASCADE;
DROP TABLE IF EXISTS score_observations CASCADE;
DROP TABLE IF EXISTS video_jobs CASCADE;
