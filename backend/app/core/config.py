import json
import logging
from typing import List, Union
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_JWT_SECRET = "reliefnet-super-secret-production-jwt-key-2026-bangladesh-relief"
_PLACEHOLDER_JWT_SECRETS = {
    _DEFAULT_JWT_SECRET,
    "super-secret-reliefnet-jwt-key-change-in-production-min-32-chars",
}


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "ReliefNet Bangladesh"
    API_V1_STR: str = "/api/v1"
    PORT: int = 8000
    HOST: str = "0.0.0.0"

    # Database
    DATABASE_URL: str = "sqlite:///./reliefnet.db"

    # CORS
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, str) and v.startswith("["):
            try:
                return json.loads(v)
            except Exception:
                return [v]
        elif isinstance(v, list):
            return v
        return []

    # Security
    JWT_SECRET: str = _DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    @model_validator(mode="after")
    def validate_production_security(self):
        secret = self.JWT_SECRET or ""
        is_placeholder = (
            secret in _PLACEHOLDER_JWT_SECRETS
            or "change-in-production" in secret.lower()
            or "super-secret" in secret.lower()
        )
        too_short = len(secret) < 32
        if self.ENVIRONMENT.lower() == "production":
            if is_placeholder or too_short:
                raise ValueError(
                    "JWT_SECRET must be set to a secure random value (min 32 chars, non-default) when ENVIRONMENT=production."
                )
            if not (self.SMS_WEBHOOK_SECRET or "").strip() or len(self.SMS_WEBHOOK_SECRET.strip()) < 16:
                raise ValueError(
                    "SMS_WEBHOOK_SECRET must be set (min 16 chars) when ENVIRONMENT=production."
                )
            if "*" in self.CORS_ORIGINS:
                raise ValueError(
                    "CORS_ORIGINS must not contain '*' when ENVIRONMENT=production."
                )
        elif is_placeholder:
            logging.getLogger("reliefnet").warning(
                "Using default development JWT_SECRET; set JWT_SECRET in environment/Secrets before public deployment."
            )
        return self

    # SMS Configuration
    SMS_PROVIDER: str = "mock"
    SMS_API_KEY: str = ""
    SMS_API_SECRET: str = ""
    SMS_FROM_NUMBER: str = "+8801700000000"
    SMS_WEBHOOK_SECRET: str = ""

    # Map Style URL
    MAP_STYLE_URL: str = "https://demotiles.maplibre.org/style.json"

    # NLP Configuration
    # NLP_MODEL_ENABLED: use the learned model (BanglishBERT, fine-tuned) for SMS parsing.
    # When false — or when the artifacts are missing — the regex parser is used.
    NLP_MODEL_ENABLED: bool = True
    NLP_ARTIFACTS_DIR: str = ""

    # LLM for the Intelligence panel. Without a key the panel uses its rules.
    # Models are tried in order; free ones are often busy.
    GEMINI_API_KEY: str = ""
    GEMINI_MODELS: str = "gemini-helium,gemini-3.8-flash,gemini-3.6-flash"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
