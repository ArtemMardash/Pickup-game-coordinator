from pathlib import Path
from typing import Literal, Self

from pydantic_settings import BaseSettings, SettingsConfigDict

from pydantic import Field, model_validator

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "pug"
    db_user: str = "pug_app"
    db_password: str = Field(min_length=1, repr=False)
    jwt_secret_key: str = Field(min_length=32, repr=False)
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)

    # Comma-separated browser origins allowed to call the API (the frontend).
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Email (plan F2). "console" prints emails to the terminal instead of
    # sending them, so nothing needs a mail account until "smtp" is chosen.
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str | None = None
    # For Gmail this is an app password, not the account password.
    smtp_password: str | None = Field(default=None, repr=False)
    # Shown as the sender; defaults to smtp_username.
    email_from: str | None = None
    # How long a failed email keeps being retried (plan: up to one hour).
    email_retry_window_seconds: int = Field(default=3600, ge=0)

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def smtp_needs_credentials(self) -> Self:
        if self.email_backend == "smtp" and not (
            self.smtp_username and self.smtp_password
        ):
            raise ValueError(
                "EMAIL_BACKEND=smtp requires SMTP_USERNAME and SMTP_PASSWORD"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
