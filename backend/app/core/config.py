from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    DATABASE_URL: str = "sqlite:///./gps_fleet.db"
    OVERSPEED_THRESHOLD_KMH: float = 80.0
    STATIONARY_SPEED_THRESHOLD_KMH: float = 2.0
    STATIONARY_DURATION_SECONDS: int = 300
    INACTIVITY_THRESHOLD_SECONDS: int = 300
    INACTIVITY_CHECK_INTERVAL_SECONDS: int = 30
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
