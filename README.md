# Wolf_bot

## Запуск
PowerShell (Windows):
```powershell
py -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Впишите BOT_TOKEN и ADMIN_IDS в файл .env
py bot.py
```

Linux/macOS:
```
pip install -r requirements.txt
BOT_TOKEN=... ADMIN_IDS=111111 python bot.py
```
`BOT_TOKEN` обязателен. Настройки читаются из `.env` рядом с `bot.py` или из переменных окружения
(переменные окружения имеют приоритет). `ADMIN_IDS` — необязательный список Telegram ID
администраторов через запятую. Не публикуйте и не отправляйте файл `.env`.
`DATABASE_URL` — PostgreSQL (необязательно). Без неё используется `wolf_game.db` рядом с `bot.py`
(путь меняется через `DB_PATH`). Запускать нужно только один экземпляр бота.

Администратор может отправить объявление во все известные боту личные и групповые чаты:
`!рассылка текст объявления`. Текст после команды поддерживает несколько строк и длинные сообщения.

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
