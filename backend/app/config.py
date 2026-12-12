from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


def normalize_db_url(raw_url: str) -> str:
    """Ensure PostgreSQL URLs use the psycopg v3 SQLAlchemy driver."""
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


class Settings(BaseSettings):
    """Application settings with Supabase PostgreSQL/Storage support and local fallback."""

    app_name: str = "AI Video Score Recognizer"
    app_version: str = "1.1.0"

    database_url: str = Field(
        default=f"sqlite:///{(BASE_DIR / 'data' / 'recognizer.db').as_posix()}",
        validation_alias=AliasChoices("AVSR_DATABASE_URL", "SUPABASE_DB_URL", "DATABASE_URL"),
    )

    # Supabase configuration (backend-only; never expose service role key to frontend)
    supabase_url: str = Field(
        default="",
        validation_alias=AliasChoices("SUPABASE_URL", "AVSR_SUPABASE_URL"),
    )
    supabase_service_role_key: str = Field(
        default="",
        validation_alias=AliasChoices("SUPABASE_SERVICE_ROLE_KEY", "AVSR_SUPABASE_SERVICE_ROLE_KEY"),
    )
    supabase_storage_bucket: str = Field(
        default="video-recognition",
        validation_alias=AliasChoices("SUPABASE_STORAGE_BUCKET", "AVSR_SUPABASE_STORAGE_BUCKET"),
    )
    require_supabase: bool = Field(
        default=False,
        validation_alias=AliasChoices("AVSR_REQUIRE_SUPABASE", "REQUIRE_SUPABASE"),
    )
    allow_local_fallback: bool = Field(
        default=True,
        validation_alias=AliasChoices("AVSR_ALLOW_LOCAL_FALLBACK", "ALLOW_LOCAL_FALLBACK"),
    )

    storage_dir: Path = BASE_DIR / "data"
    videos_dir: Path = BASE_DIR / "data" / "videos"
    frames_dir: Path = BASE_DIR / "data" / "frames"
    panels_dir: Path = BASE_DIR / "data" / "panels"
    exports_dir: Path = BASE_DIR / "data" / "exports"

    # Frame extraction & deduplication defaults
    default_frame_interval_sec: float = 1.5
    scene_diff_threshold: float = 0.08
    phash_hamming_threshold: int = 4

    # Standard PUBG Mobile / BGMI upper-left elimination panel ROI (normalized 0.0 - 1.0)
    elim_roi_x: float = 0.012
    elim_roi_y: float = 0.040
    elim_roi_w: float = 0.165
    elim_roi_h: float = 0.220

    # OCR engine preference: "auto" (RapidOCR -> PaddleOCR), "rapidocr", "paddleocr"
    ocr_engine: str = "auto"

    # Confidence thresholds (recognition certainty, not statistical correctness)
    confidence_high: float = 0.90
    confidence_medium: float = 0.70
    confidence_low: float = 0.40

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    model_config = SettingsConfigDict(env_prefix="AVSR_", env_file=".env", extra="ignore")

    @property
    def effective_database_url(self) -> str:
        return normalize_db_url(self.database_url)

    @property
    def is_postgres(self) -> bool:
        return self.effective_database_url.startswith("postgresql")

    @property
    def has_supabase_storage(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    def default_roi(self) -> dict[str, float]:
        return {
            "x": self.elim_roi_x,
            "y": self.elim_roi_y,
            "w": self.elim_roi_w,
            "h": self.elim_roi_h,
        }

    def ensure_dirs(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.panels_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
