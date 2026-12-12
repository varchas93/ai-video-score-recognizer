# AI Video Score Recognizer (BGMI / PUBG MVP)

An independent AI-powered esports video and live-stream data extraction platform built with **FastAPI**, **OpenCV**, **FFmpeg (`imageio-ffmpeg`)**, **RapidOCR (PaddleOCR PP-OCRv4)**, **SQLite/PostgreSQL**, and a **Next.js** Recognition Dashboard.

## Key Features Implemented

- **Video Source Manager**: Submit YouTube video URLs, live-stream URLs, upload local MP4/MKV files, or launch a 1-click synthetic BGMI sample match (`POST /api/videos/demo-sample`). Supports `Start / Resume`, `Pause`, and `Stop` controls.
- **Video Processing Engine**: Configurable frame interval sampling, resolution normalization, scene-change scoring, and 64-bit dHash perceptual deduplication to skip identical consecutive scoreboard screens.
- **AI Scoreboard Detection (BGMI/PUBG)**: Multi-signal visual overlay + keyword-confirmed scoreboard detector distinguishing gameplay frames from `match_standings`, `player_stats_card`, and `scoreboard_table` screens.
- **OCR & Data Recognition**: Pluggable `OCRAdapter` interface (`RapidOCRAdapter` using PaddleOCR PP-OCRv4 ONNX models + optional native `PaddleOCRAdapter`) with spatial table row/column clustering for **Player Name**, **Team Name**, **Kills**, **Damage**, **Assists**, **Placement**, **Survival Time**, **Match Number**, and **Tournament**.
- **Audit-First Persistence & Manual Correction**: Every observation retains its source video, timestamp, raw OCR text, and confidence tier (`high`, `medium`, `low`, `unreadable`). Similar player names are flagged (`possible_spelling_variant_of`) rather than auto-merged, and manual corrections append to `recognition_history` without overwriting raw OCR data.
- **Exports**: Filtered CSV and Excel (`.xlsx`) downloads.

## Running Locally

### 1. Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 2. Frontend (Next.js Dashboard)

```powershell
cd frontend
npm.cmd run dev
```

Open `http://localhost:3000` in your browser and click **Run Sample BGMI Match** on the Dashboard to watch the full extraction pipeline in real time.

### 3. Run Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
