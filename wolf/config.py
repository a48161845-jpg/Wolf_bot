"""Настройки из переменных окружения."""
import os

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.path.join(ROOT, ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
# postgres://user:password@host:5432/dbname — если не задана, используется файл SQLite
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
# по умолчанию wolf_game.db рядом с bot.py (как и раньше)
DB_PATH = os.getenv("DB_PATH", os.path.join(ROOT, "wolf_game.db"))
# ADMIN_IDS="111111,222222"
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
