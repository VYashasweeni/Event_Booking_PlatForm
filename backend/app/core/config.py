from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration. All values overridable via environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Supabase's direct PostgreSQL endpoint. Set the database password in backend/.env.
    DATABASE_URL: str = "postgresql+asyncpg://postgres:[YOUR-DATABASE-PASSWORD]@db.htiqmwelaxtagjowblvn.supabase.co:5432/postgres?ssl=require"
    # Keep tests on a separate database: the test fixture recreates its schema.
    TEST_DATABASE_URL: str = "postgresql+asyncpg://postgres:[YOUR-TEST-DATABASE-PASSWORD]@db.YOUR-TEST-PROJECT-REF.supabase.co:5432/postgres?ssl=require"

    JWT_SECRET: str = "dev-secret-change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    HOLD_TTL_SECONDS: int = 120  # default hold TTL = 2 minutes
    MAX_HOLD_TTL_SECONDS: int = 3600
    MAX_HOLD_QUANTITY: int = 10
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE_SECONDS: int = 1800
    AUTH_LOGIN_RATE_LIMIT: int = 10
    AUTH_REGISTER_RATE_LIMIT: int = 5

    EXPIRATION_BATCH_SIZE: int = 500
    EXPIRATION_POLL_SECONDS: int = 5

    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "info"

    CORS_ORIGINS: str = "*"

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.MAX_HOLD_TTL_SECONDS <= 0:
            raise ValueError("MAX_HOLD_TTL_SECONDS must be positive")
        if self.HOLD_TTL_SECONDS <= 0 or self.HOLD_TTL_SECONDS > self.MAX_HOLD_TTL_SECONDS:
            raise ValueError("HOLD_TTL_SECONDS must be positive and no greater than MAX_HOLD_TTL_SECONDS")
        if self.MAX_HOLD_QUANTITY <= 0:
            raise ValueError("MAX_HOLD_QUANTITY must be positive")
        if self.ENVIRONMENT.lower() == "production":
            if len(self.JWT_SECRET) < 32 or self.JWT_SECRET == "dev-secret-change-me-in-production":
                raise ValueError("JWT_SECRET must be a unique value with at least 32 characters in production")
            if "*" in [origin.strip() for origin in self.CORS_ORIGINS.split(",")]:
                raise ValueError("CORS_ORIGINS must list explicit origins in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
