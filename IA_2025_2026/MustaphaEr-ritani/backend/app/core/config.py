"""
Application configuration using Pydantic Settings.
Values are loaded from .env file or environment variables.
"""

import logging
import secrets

from pydantic_settings import BaseSettings
from typing import List, Optional, Union
from pydantic import field_validator, model_validator

logger = logging.getLogger(__name__)

# Example values published in this repository must never sign real tokens.
_EXAMPLE_SECRET_PREFIXES = ("change", "your-", "super-secret", "dev_")


class Settings(BaseSettings):
    # MongoDB
    MONGODB_URL: str = "mongodb://localhost:27017"
    DATABASE_NAME: str = "cv_screening"

    # JWT
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # The first account can always be created; the next ones only if this is true.
    ALLOW_REGISTRATION: bool = False

    # App
    APP_ENV: str = "development"
    ALLOWED_ORIGINS: Union[List[str], str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # NLP Model
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Gemini API
    GEMINI_API_KEY: Optional[str] = None

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @model_validator(mode="after")
    def check_secret_key(self):
        """Refuse missing or publicly known signing keys: they let anyone forge a token."""
        key = self.SECRET_KEY
        if len(key) >= 32 and not key.startswith(_EXAMPLE_SECRET_PREFIXES):
            return self
        if self.APP_ENV == "production":
            raise ValueError(
                "SECRET_KEY is missing or is an example value. Generate one with: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        logger.warning(
            "SECRET_KEY is missing or is an example value: using a temporary random key. "
            "Users will have to log in again after each restart."
        )
        self.SECRET_KEY = secrets.token_urlsafe(48)
        return self

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
