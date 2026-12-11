import os
from pathlib import Path
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, AliasChoices, model_validator

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[
            str(BASE_DIR / ".env"),
            str(BASE_DIR.parent / ".env"),
            ".env",
            "backend/.env",
        ],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server Configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True
    APP_NAME: str = "Asemanha Flight Tracking API"
    APP_VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # AirLabs API Configuration (https://airlabs.co/docs/flights)
    AIRLABS_BASE_URL: str = "https://airlabs.co/api/v9"
    AIRLABS_API_KEY: Optional[str] = Field(
        default="15d21aa3-9c9d-4ad0-ba71-5eedcb2b2f7b",
        validation_alias=AliasChoices("AIRLABS_API_KEY", "api_key", "AIRLABS_KEY")
    )
    AIRLABS_REQUEST_TIMEOUT: float = 30.0
    AIRLABS_CONNECT_TIMEOUT: float = 20.0

    # Scheduled Sync & Quota Protection (Free API Optimization)
    # Configure sync interval in hours (e.g. 4 for every 4 hours, 2 for every 2 hours)
    AIRLABS_SYNC_INTERVAL_HOURS: Optional[float] = Field(
        default=None,
        validation_alias=AliasChoices(
            "AIRLABS_SYNC_INTERVAL_HOURS",
            "AIRLABS_REQUEST_INTERVAL_HOURS",
            "sync_interval_hours",
        ),
    )
    AIRLABS_SYNC_INTERVAL_SECONDS: int = 7200
    AIRLABS_MAX_DAILY_REQUESTS: int = 10
    AIRLABS_FETCH_GLOBAL: bool = True
    AIRLABS_AUTO_SYNC_ENABLED: bool = True
    AIRLABS_CACHE_FILE: str = "app/data/aircraft_cache.json"

    # Proxy Configuration (Optional)
    PROXY_URL: Optional[str] = None
    USE_SYSTEM_PROXY: bool = False

    # Cache Settings
    CACHE_TTL_SECONDS: int = 7200
    FALLBACK_SAMPLE_CACHE: bool = True

    @model_validator(mode="after")
    def calculate_sync_interval(self) -> "Settings":
        if self.AIRLABS_SYNC_INTERVAL_HOURS is not None and self.AIRLABS_SYNC_INTERVAL_HOURS > 0:
            self.AIRLABS_SYNC_INTERVAL_SECONDS = int(self.AIRLABS_SYNC_INTERVAL_HOURS * 3600)
        else:
            self.AIRLABS_SYNC_INTERVAL_HOURS = round(self.AIRLABS_SYNC_INTERVAL_SECONDS / 3600.0, 2)
        self.CACHE_TTL_SECONDS = self.AIRLABS_SYNC_INTERVAL_SECONDS
        return self

    # Default Bounding Box (Iran airspace coordinates)
    DEFAULT_LAMIN: Optional[float] = 24.0
    DEFAULT_LOMIN: Optional[float] = 44.0
    DEFAULT_LAMAX: Optional[float] = 40.0
    DEFAULT_LOMAX: Optional[float] = 64.0

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "https://www.asemanyar.ir",
        "https://asemanyar.ir",
    ]

    # Database Configuration (Neon PostgreSQL)
    DATABASE_URL: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED"),
    )
    DATABASE_URL_UNPOOLED: Optional[str] = None

    # Authentication / JWT Configuration
    JWT_SECRET_KEY: str = Field(
        default="asemanha-dev-jwt-secret-change-in-production-9f8a7b6c5d4e3f2a1b",
        validation_alias=AliasChoices("JWT_SECRET_KEY", "SECRET_KEY"),
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Google OAuth2 Configuration
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: Optional[str] = None
    FRONTEND_URL: str = "https://www.asemanyar.ir"


settings = Settings()
