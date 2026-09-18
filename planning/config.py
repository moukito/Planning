from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    bot_token: str
    database_path: Path
    reminder_minutes: int = 30

    @classmethod
    def from_environment(cls) -> Settings:
        load_dotenv()
        token = os.getenv("BOT_TOKEN")
        if not token:
            raise RuntimeError("BOT_TOKEN is required in .env")

        return cls(
            bot_token=token,
            database_path=Path(os.getenv("DATABASE_PATH", "planning.db")),
            reminder_minutes=int(os.getenv("REMINDER_MINUTES", "30")),
        )
