"""Мелкие общие функции без зависимостей от Telegram и базы."""
import re
from datetime import datetime, timedelta, timezone


class GameError(Exception):
    """Действие невозможно. Текст показывается игроку, транзакция откатывается."""


def now() -> datetime:
    """Текущее время UTC без tzinfo (в таком виде даты лежат в базе)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso_in(seconds: float) -> str:
    return (now() + timedelta(seconds=seconds)).isoformat()


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def fmt_time(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def time_left(iso: str) -> str:
    return fmt_time((parse_time(iso) - now()).total_seconds())


def normalize(text: str | None) -> str:
    """Регистр, ё/е, лишние пробелы и знаки в конце не важны для команд."""
    if not text:
        return ""
    text = text.strip().lower().replace("ё", "е")
    text = re.sub(r"[.,!?;:]+$", "", text)
    return re.sub(r"\s+", " ", text)


def tag(name: str | None, username: str | None) -> str:
    name = name or "Игрок"
    return f"{name} (@{username})" if username else name
