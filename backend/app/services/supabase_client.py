from pathlib import Path
from app.config import settings


class SupabaseServiceError(RuntimeError):
    """Raised when Supabase Storage or Database operations fail."""


def _get_supabase_client():
    if not settings.has_supabase_storage:
        raise SupabaseServiceError(
            "Supabase Storage is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
        )
    from supabase import create_client

    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def check_supabase_storage() -> tuple[bool, str | None]:
    """Verify Supabase Storage connectivity and bucket availability."""
    if not settings.has_supabase_storage:
        return False, "SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY not set"
    try:
        client = _get_supabase_client()
        buckets = client.storage.list_buckets()
        bucket_names = {getattr(b, "name", None) or (b.get("name") if isinstance(b, dict) else None) for b in buckets}
        if settings.supabase_storage_bucket not in bucket_names:
            client.storage.create_bucket(settings.supabase_storage_bucket, options={"public": False})
        return True, None
    except Exception as exc:
        return False, str(exc)


def store_video_clip(job_id: str, filename: str, file_bytes: bytes) -> tuple[str, Path]:
    """
    Persist uploaded MP4 clip to Supabase Storage (when configured) and a local working copy
    so OpenCV/FFmpeg can read frames reliably.
    """
    local_dir = settings.videos_dir / job_id
    local_dir.mkdir(parents=True, exist_ok=True)
    local_path = local_dir / Path(filename).name
    local_path.write_bytes(file_bytes)

    if settings.has_supabase_storage:
        storage_key = f"videos/{job_id}/{Path(filename).name}"
        try:
            client = _get_supabase_client()
            check_ok, err = check_supabase_storage()
            if not check_ok:
                raise SupabaseServiceError(f"Supabase Storage unavailable: {err}")
            client.storage.from_(settings.supabase_storage_bucket).upload(
                path=storage_key,
                file=file_bytes,
                file_options={"content-type": "video/mp4", "upsert": "true"},
            )
            return storage_key, local_path
        except Exception as exc:
            raise SupabaseServiceError(f"Failed to upload video to Supabase Storage: {exc}") from exc

    if settings.require_supabase or not settings.allow_local_fallback:
        raise SupabaseServiceError(
            "Supabase Storage is required (AVSR_REQUIRE_SUPABASE=true) but SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY are missing."
        )

    return str(local_path), local_path


def store_panel_crop(job_id: str, frame_number: int, image_bytes: bytes) -> str:
    """
    Store cropped upper-left ROI screenshot in Supabase Storage (when configured)
    and keep a local copy for fast serving.
    """
    local_dir = settings.panels_dir / job_id
    local_dir.mkdir(parents=True, exist_ok=True)
    local_path = local_dir / f"panel_{frame_number:06d}.jpg"
    local_path.write_bytes(image_bytes)

    if settings.has_supabase_storage:
        storage_key = f"panels/{job_id}/panel_{frame_number:06d}.jpg"
        try:
            client = _get_supabase_client()
            client.storage.from_(settings.supabase_storage_bucket).upload(
                path=storage_key,
                file=image_bytes,
                file_options={"content-type": "image/jpeg", "upsert": "true"},
            )
            return storage_key
        except Exception as exc:
            raise SupabaseServiceError(f"Failed to upload cropped panel to Supabase Storage: {exc}") from exc

    if settings.require_supabase or not settings.allow_local_fallback:
        raise SupabaseServiceError("Supabase Storage is required to persist cropped panel images.")

    return str(local_path)


def fetch_panel_crop_bytes(cropped_image_path: str) -> bytes:
    """Load cropped panel image bytes from local cache or Supabase Storage."""
    p = Path(cropped_image_path)
    if p.exists():
        return p.read_bytes()

    # Check local mirror under settings.panels_dir if cropped_image_path is a storage key like panels/<job>/<file>
    parts = cropped_image_path.split("/")
    if len(parts) >= 3 and parts[0] == "panels":
        mirror = settings.panels_dir / parts[1] / parts[2]
        if mirror.exists():
            return mirror.read_bytes()

    if settings.has_supabase_storage:
        client = _get_supabase_client()
        return client.storage.from_(settings.supabase_storage_bucket).download(cropped_image_path)

    raise FileNotFoundError(f"Cropped panel image not found: {cropped_image_path}")
