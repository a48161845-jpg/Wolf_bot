# Wolf_bot

## Запуск
```
pip install -r requirements.txt
BOT_TOKEN=... ADMIN_IDS=111111 python bot.py
```
`DATABASE_URL` — PostgreSQL (необязательно). Без неё используется `wolf_game.db` рядом с `bot.py`
(путь меняется через `DB_PATH`). Запускать нужно только один экземпляр бота.

## Где что лежит
| Файл | Что внутри |
|---|---|
| `bot.py` | запуск |
| `wolf/content.py` | цены, места походов, добыча, задания, скины, РП |
| `wolf/config.py` | переменные окружения |
| `wolf/app.py` | сборка бота и обработка ошибок |
| `wolf/db.py`, `wolf/schema.py` | база данных |
| `wolf/game/` | игровая логика (без Telegram) |
| `wolf/handlers/` | команды и кнопки |
| `wolf/tg.py`, `wolf/middlewares.py`, `wolf/commands.py` | общие инструменты Telegram |
| `wolf/background.py` | возвращение из походов, бои, костёр, голод |

Новое место для похода добавляется одной записью в `LOCATIONS` (`wolf/content.py`).
