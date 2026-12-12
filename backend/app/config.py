from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings with SQLite default and PostgreSQL-ready URL."""

    app_name: str = "AI Video Score Recognizer"
    app_version: str = "1.0.0"

    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'recognizer.db').as_posix()}"

    storage_dir: Path = BASE_DIR / "data"
    videos_dir: Path = BASE_DIR / "data" / "videos"
    frames_dir: Path = BASE_DIR / "data" / "frames"
    exports_dir: Path = BASE_DIR / "data" / "exports"

    # Frame extraction & deduplication defaults
    default_frame_interval_sec: float = 1.0
    scene_diff_threshold: float = 0.08
    phash_hamming_threshold: int = 4

    # OCR engine preference: "auto" (RapidOCR -> PaddleOCR -> fallback), "rapidocr", "paddleocr"
    ocr_engine: str = "auto"

    # Confidence thresholds (recognition certainty, not statistical correctness)
    confidence_high: float = 0.90
    confidence_medium: float = 0.70
    confidence_low: float = 0.40

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    model_config = SettingsConfigDict(env_prefix="AVSR_", env_file=".env", extra="ignore")

    def ensure_dirs(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
