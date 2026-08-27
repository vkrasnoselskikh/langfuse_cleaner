from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


class ConfigurationError(ValueError):
    """Raised when required configuration is missing or invalid."""


def _positive_int(name: str, value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if parsed <= 0:
        raise ConfigurationError(f"{name} must be greater than zero")
    return parsed


def _positive_float(name: str, value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number") from exc
    if parsed <= 0:
        raise ConfigurationError(f"{name} must be greater than zero")
    return parsed


@dataclass(frozen=True, slots=True)
class Settings:
    host: str
    public_key: str
    secret_key: str
    retention_days: int = 90
    page_size: int = 100
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()

        public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        missing = [
            name
            for name, value in (
                ("LANGFUSE_PUBLIC_KEY", public_key),
                ("LANGFUSE_SECRET_KEY", secret_key),
            )
            if not value
        ]
        if missing:
            raise ConfigurationError(
                "Required environment variables are missing: " + ", ".join(missing)
            )

        host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").strip().rstrip("/")
        if not host.startswith(("http://", "https://")):
            raise ConfigurationError("LANGFUSE_HOST must start with http:// or https://")

        retention_days = _positive_int(
            "LANGFUSE_RETENTION_DAYS", os.getenv("LANGFUSE_RETENTION_DAYS", "90")
        )
        page_size = _positive_int("LANGFUSE_PAGE_SIZE", os.getenv("LANGFUSE_PAGE_SIZE", "100"))
        timeout_seconds = _positive_float(
            "LANGFUSE_TIMEOUT_SECONDS", os.getenv("LANGFUSE_TIMEOUT_SECONDS", "30")
        )

        return cls(
            host=host,
            public_key=public_key,
            secret_key=secret_key,
            retention_days=retention_days,
            page_size=page_size,
            timeout_seconds=timeout_seconds,
        )
