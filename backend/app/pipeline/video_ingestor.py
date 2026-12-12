from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import subprocess
import cv2
import numpy as np

from app.config import settings


@dataclass
class VideoMetadata:
    title: str
    duration_sec: float | None
    fps: float
    resolution: str
    is_live: bool
    local_path: str | None
    stream_url: str | None


def compute_dhash(frame_bgr: np.ndarray, hash_size: int = 16) -> str:
    """Compute a 256-bit difference hash (dHash) hex string for fine-grained frame deduplication."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = 0
    for val in diff.flatten():
        bits = (bits << 1) | int(bool(val))
    hex_len = (hash_size * hash_size) // 4
    return f"{bits:0{hex_len}x}"


def hamming_distance_hex(h1: str | None, h2: str | None) -> int:
    if not h1 or not h2:
        return 256
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def compute_scene_diff(prev_gray: np.ndarray | None, curr_gray: np.ndarray) -> float:
    """Normalized mean absolute pixel difference in [0.0, 1.0]."""
    if prev_gray is None:
        return 1.0
    if prev_gray.shape != curr_gray.shape:
        return 1.0
    diff = cv2.absdiff(prev_gray, curr_gray)
    return float(np.mean(diff) / 255.0)


def resolve_youtube_source(url: str, video_id: int, download_recorded: bool = True) -> VideoMetadata:
    """
    Resolve YouTube video/live-stream metadata (and download recorded videos via yt-dlp).
    Respects platform access boundaries via official yt-dlp extraction.
    """
    import yt_dlp

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "noplaylist": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    title = info.get("title") or f"YouTube Source #{video_id}"
    is_live = bool(info.get("is_live"))
    duration = float(info["duration"]) if info.get("duration") else None
    fps = float(info.get("fps") or 30.0)
    width = info.get("width") or 1280
    height = info.get("height") or 720
    resolution = f"{width}x{height}"

    if is_live or not download_recorded:
        stream_url = info.get("url")
        return VideoMetadata(
            title=title,
            duration_sec=duration,
            fps=fps,
            resolution=resolution,
            is_live=is_live,
            local_path=None,
            stream_url=stream_url,
        )

    out_template = str(settings.videos_dir / f"video_{video_id}.%(ext)s")
    dl_opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": out_template,
        "noplaylist": True,
    }
    try:
        import imageio_ffmpeg
        dl_opts["ffmpeg_location"] = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass

    with yt_dlp.YoutubeDL(dl_opts) as ydl:
        downloaded = ydl.extract_info(url, download=True)
        filepath = Path(ydl.prepare_filename(downloaded))
        if not filepath.exists():
            mp4_candidate = filepath.with_suffix(".mp4")
            if mp4_candidate.exists():
                filepath = mp4_candidate

    return VideoMetadata(
        title=title,
        duration_sec=duration,
        fps=fps,
        resolution=resolution,
        is_live=False,
        local_path=str(filepath),
        stream_url=None,
    )


def inspect_local_video(path: str) -> VideoMetadata:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError(f"Unable to open video file: {path}")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = float(frame_count / fps) if fps > 0 and frame_count > 0 else None
        return VideoMetadata(
            title=Path(path).stem,
            duration_sec=duration,
            fps=float(fps),
            resolution=f"{width}x{height}",
            is_live=False,
            local_path=path,
            stream_url=None,
        )
    finally:
        cap.release()


def normalize_frame(frame_bgr: np.ndarray, target_width: int = 1280) -> np.ndarray:
    """Normalize resolution while preserving aspect ratio for consistent OCR/detection."""
    h, w = frame_bgr.shape[:2]
    if w == 0 or h == 0:
        return frame_bgr
    if w == target_width:
        return frame_bgr
    scale = target_width / float(w)
    new_h = max(1, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    return cv2.resize(frame_bgr, (target_width, new_h), interpolation=interp)


def extract_frames_ffmpeg_fallback(video_path: str, output_dir: Path, interval_sec: float) -> list[tuple[float, Path]]:
    """Fallback frame extraction using bundled imageio-ffmpeg if OpenCV cannot decode a codec."""
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    output_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(output_dir / "ffmpeg_frame_%05d.jpg")
    fps_filter = f"fps=1/{max(0.25, interval_sec)}"
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        video_path,
        "-vf",
        fps_filter,
        "-q:v",
        "2",
        pattern,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    files = sorted(output_dir.glob("ffmpeg_frame_*.jpg"))
    return [(idx * interval_sec, f) for idx, f in enumerate(files)]


def iter_sampled_frames(
    source_path_or_url: str,
    interval_sec: float = 1.0,
    start_sec: float = 0.0,
    should_stop: Callable[[], bool] | None = None,
):
    """
    Yield (timestamp_sec, frame_index, frame_bgr, scene_diff_score, dhash)
    at configurable intervals, skipping frames only minimally changed when desired.
    """
    cap = cv2.VideoCapture(source_path_or_url)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video stream: {source_path_or_url}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        if fps <= 0 or fps > 240:
            fps = 30.0
        step_frames = max(1, int(round(fps * interval_sec)))

        if start_sec > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, start_sec * 1000.0)

        prev_small_gray: np.ndarray | None = None
        frame_idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES) or 0)

        while True:
            if should_stop and should_stop():
                break

            ret, frame = cap.read()
            if not ret or frame is None:
                break

            if frame_idx % step_frames == 0:
                timestamp_sec = float(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
                if timestamp_sec <= 0 and frame_idx > 0:
                    timestamp_sec = frame_idx / fps

                norm = normalize_frame(frame, target_width=1280)
                small = cv2.resize(cv2.cvtColor(norm, cv2.COLOR_BGR2GRAY), (160, 90))
                scene_diff = compute_scene_diff(prev_small_gray, small)
                prev_small_gray = small
                dhash = compute_dhash(norm)

                yield round(timestamp_sec, 2), frame_idx, norm, round(scene_diff, 4), dhash

            frame_idx += 1
    finally:
        cap.release()
