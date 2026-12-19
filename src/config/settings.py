"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ENVIRONMENT_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True)
class Settings:
    """Environment-backed application configuration."""

    database_path: Path = Path("data/knightnudge.sqlite3")
    stockfish_path: str | None = None
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None

    @classmethod
    def from_environment(cls) -> Settings:
        """Build settings from process variables and the repository `.env`.

        Existing process environment values take precedence over values loaded
        from ``.env``. Empty optional values are normalized to ``None``; the
        database path defaults to ``data/knightnudge.sqlite3``.

        Returns:
            A settings object containing the database, Stockfish executable
            path override, and optional LLM configuration. The path override
            can be unset when Stockfish is available on ``PATH``.
        """
        load_dotenv(ENVIRONMENT_FILE)
        database_path = Path(
            os.getenv("KNIGHTNUDGE_DATABASE_PATH", "data/knightnudge.sqlite3")
        ).expanduser()
        return cls(
            database_path=database_path,
            stockfish_path=_optional_environment_value("STOCKFISH_PATH"),
            llm_api_key=_optional_environment_value("LLM_API_KEY"),
            llm_base_url=_optional_environment_value("LLM_BASE_URL"),
            llm_model=_optional_environment_value("LLM_MODEL"),
        )


def _optional_environment_value(name: str) -> str | None:
    """Read an optional environment variable, treating blanks as unset.

    Args:
        name: Environment variable name to read.

    Returns:
        The stripped value, or ``None`` if it is missing or whitespace-only.
    """
    value = os.getenv(name)
    return value.strip() if value and value.strip() else None
