# AI Video Score Recognizer (PUBG Mobile / BGMI + Supabase)

An AI-powered esports video extraction system built with **FastAPI**, **OpenCV**, **FFmpeg (`imageio-ffmpeg`)**, **RapidOCR (PaddleOCR PP-OCRv4)**, **Supabase (PostgreSQL + Storage)**, and a **Next.js** dashboard.

## Core Capabilities

### 1. PUBG Mobile / BGMI Upper-Left Elimination Panel Extractor (Upgraded)
- **Fixed, Configurable Upper-Left ROI**: Crops only the standard upper-left squad elimination panel (`x=0.01, y=0.02, w=0.26, h=0.26` normalized across any video resolution), ignoring gameplay and right-side kill feeds/scoreboards.
- **Computer-Vision Panel Detection (Pre-OCR)**: Evaluates dark HUD panel backdrops, bright text contrast, stacked horizontal row bands, and rectangular contours before invoking OCR. Frames without a visible panel are skipped without creating empty records.
- **Image Preprocessing & Modular OCR**: Upscales cropped ROI (`>=2.5x`), denoises with a bilateral filter, enhances contrast via CLAHE, sharpens text, and extracts team name, team elimination total, player names, individual eliminations, and per-field confidence scores while preserving raw OCR text.
- **Historical Observation Tracking**: Saves separate timestamped snapshots (`score_observations` + `player_observations`) whenever elimination counts change, while deduplicating identical consecutive frames and enforcing `(video_job_id, frame_number)` and `(video_job_id, video_timestamp)` unique constraints.
- **Supabase Integration**: Persists structured records in **Supabase PostgreSQL** and stores uploaded MP4 clips + cropped ROI screenshots in **Supabase Storage** (with local SQLite/disk fallback available for offline testing when `AVSR_REQUIRE_SUPABASE=false`).

### 2. Full-Screen Broadcast Scoreboard Pipeline (Preserved)
- Retains all original video manager, full-screen scoreboard recognition, manual correction audit trail, and WebSocket progress features.

---

## Supabase Setup Instructions

1. **Create a Supabase Project** at https://supabase.com and open **SQL Editor**.
2. **Apply Database Migration**:
   Run [backend/migrations/001_elimination_panel_supabase.sql](backend/migrations/001_elimination_panel_supabase.sql) in the Supabase SQL Editor.
   *(To revert, run [backend/migrations/001_elimination_panel_supabase_down.sql](backend/migrations/001_elimination_panel_supabase_down.sql).)*
3. **Create / Configure Storage**:
   Create a private Storage bucket named `video-recognition` (or let the backend auto-create it on first check using the service-role key). Keep the bucket private; the backend serves cropped screenshots securely via `/api/elim/observations/{obs_id}/image`.
4. **Configure Backend Environment Variables**:
   Copy `backend/.env.example` to `backend/.env` and fill in your credentials (never commit `.env` or expose `SUPABASE_SERVICE_ROLE_KEY` to `frontend/`):

   ```env
   AVSR_DATABASE_URL=postgresql+psycopg://postgres.<project_ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   AVSR_REQUIRE_SUPABASE=true
   AVSR_ALLOW_LOCAL_FALLBACK=false
   SUPABASE_URL=https://<project_ref>.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=<your-service-role-key>
   SUPABASE_STORAGE_BUCKET=video-recognition
   ```

---

## Running Locally

### 1. Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API docs: `http://localhost:8000/docs`

### 2. Frontend (Next.js Dashboard)

```powershell
cd frontend
npm.cmd run dev
```

Open `http://localhost:3000`. Use the **Elimination Panel** tab to upload an MP4 clip (or click **Run Sample BGMI Elim Clip**), configure the frame extraction interval / ROI crop coordinates, inspect cropped screenshots, and export results to **CSV** or **Excel (.xlsx)**.

### 3. Run Automated Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
