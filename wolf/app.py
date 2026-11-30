"""Сборка и запуск бота."""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import ErrorEvent

from . import background, config, handlers, schema
from .db import db
from .game import inventory, state
from .middlewares import CallbackGuard, KnownChats
from .tg import Notifier, RetryAfterMiddleware, alert, reply
from .util import GameError

log = logging.getLogger("wolf_bot")


async def on_error(event: ErrorEvent):
    """GameError — обычный отказ игроку, остальное пишется в лог."""
    callback, message = event.update.callback_query, event.update.message
    expected = isinstance(event.exception, GameError)
    if not expected:
        log.error("Ошибка при обработке апдейта %s", event.update.update_id, exc_info=event.exception)
    text = str(event.exception) if expected else "⚠️ Что-то пошло не так, попробуйте ещё раз."
    try:
        if callback:
            await alert(callback, text)
        elif message:
            await reply(message, text)
    except Exception as e:
        log.warning("Не удалось сообщить об ошибке: %s", e)
    return True


async def prepare_database():
    db.open(config.DATABASE_URL, config.DB_PATH)
    await db.write((), schema.init)
    await db.write((), inventory.load_skins)
    await db.write((), state.load)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    known_chats = KnownChats()
    dp.message.outer_middleware(known_chats)
    dp.callback_query.outer_middleware(known_chats.on_callback)
    dp.callback_query.outer_middleware(CallbackGuard())
    dp.errors.register(on_error)
    handlers.setup(dp)
    return dp


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN:
        raise SystemExit("Не задана переменная окружения BOT_TOKEN")
    bot = Bot(token=config.BOT_TOKEN, session=AiohttpSession(timeout=15))
    bot.session.middleware(RetryAfterMiddleware())
    await prepare_database()
    db.on_notes = Notifier(bot)
    dp = build_dispatcher()
    worker = asyncio.create_task(background.run())
    log.info("Бот запущен")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()


if __name__ == "__main__":
    asyncio.run(main())
