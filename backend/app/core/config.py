import json
import logging
from typing import List, Union
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_JWT_SECRET = "reliefnet-super-secret-production-jwt-key-2026-bangladesh-relief"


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
        "*"
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, str) and v.startswith("["):
            try:
                return json.loads(v)
            except Exception:
                return [v]
        elif isinstance(v, list):
            return v
        return ["*"]

    # Security
    JWT_SECRET: str = _DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    @model_validator(mode="after")
    def validate_production_security(self):
        is_default = self.JWT_SECRET == _DEFAULT_JWT_SECRET
        too_short = len(self.JWT_SECRET or "") < 32
        if self.ENVIRONMENT.lower() == "production" and (is_default or too_short):
            raise ValueError(
                "JWT_SECRET must be set to a secure random value (min 32 chars) when ENVIRONMENT=production."
            )
        if is_default:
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
    # NLP_MODEL_ENABLED: use the learned BanglaBERT NLU model for SMS parsing.
    # When false — or when the artifacts are missing — the regex parser is used.
    NLP_MODEL_ENABLED: bool = True
    NLP_ARTIFACTS_DIR: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
