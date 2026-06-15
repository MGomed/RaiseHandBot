import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: Path
    default_timezone: str


def load_config() -> Config:
    load_dotenv()
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is not set (check .env)")
    db_path = Path(os.environ.get("DB_PATH", "data/askbot.db"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return Config(
        bot_token=token,
        db_path=db_path,
        default_timezone=os.environ.get("DEFAULT_TIMEZONE", "Europe/Moscow"),
    )
