import time

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

from ..db import db
from ..tg import alert, register, reply

router = Router(name="common")
fallback_router = Router(name="fallback")

HELP = """📖 ПОМОЩЬ ПО БОТУ
————————————

🐺 ОСНОВНОЕ
«профиль» — карточка игрока
«волк» — ваш питомец (приручение / уход)
«твой волк» (ответом или @username) — чужой питомец
«бонус» / «подарок» — бонус раз в 24ч
«квесты» / «задания» — список заданий

🗺 ПОХОДЫ
«куда» — все места
«лес», «охота», «река», «болото», «горы», «пещера», «руины»
«костер» — готовка мяса
«зелья» — инвентарь зелий
«арена» — бои волков
«бой» (ответом) — вызвать игрока

🔑 «ларец» — открыть ларец
🏪 «магазин» — скины, зелья, кольца

💍 БРАК
«пожениться» (ответом) — предложение
«брак» — карточка пары, «брак действия» — действия
«покормить партнера», «развод»

🎭 РП-команды: /rphelp

🔁 ПЕРЕДАЧА
!передать <кол-во> <ресурс> @username
(мясо, дерево, готовое мясо, зелья, руны, ключи, кольца, доллары)

🛠 ДЛЯ АДМИНОВ
!выдать <кол-во> <ресурс> @username
!скин_стикер <имя> @username (реплаем на стикер)
!admin @username — права администратора
!рассылка <текст>"""


@router.message(CommandStart())
async def cmd_start(message: Message):
    await register(message.from_user)
    await reply(message, "Добро пожаловать! 🐺\n«профиль» — карточка игрока\n«волк» — питомец\n"
                         "«бонус» — ежедневный бонус\n«квесты» — задания\n\nВсе команды: /help")


@router.message(Command("help"))
async def cmd_help(message: Message):
    await reply(message, HELP)


@router.message(Command("ping"))
async def cmd_ping(message: Message):
    started = time.monotonic()
    await db.read(lambda tx: tx.one("SELECT 1 AS ok"))
    await reply(message, f"🏓 Понг!\nБаза данных: {(time.monotonic() - started) * 1000:.0f} мс")


@fallback_router.callback_query()
async def stale_button(callback: CallbackQuery):
    await alert(callback, "Это меню устарело. Напишите «профиль» или «волк».")
