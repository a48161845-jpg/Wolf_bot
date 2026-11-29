"""Подключение обработчиков. Порядок важен."""
from aiogram import Dispatcher

from .. import commands
from . import (activities, admin, campfire, common, fights, games, marriage, naming, pet, profile,
               rp, shop, transfer)


def setup(dp: Dispatcher):
    dp.include_routers(
        naming.reply_router,    # ответ с именем питомца — раньше обычных команд
        common.router,
        admin.router,
        transfer.router,
        pet.router,
        profile.router,
        activities.router,
        fights.router,
        campfire.router,
        shop.router,
        games.router,
        marriage.router,
        naming.router,
        rp.router,
        commands.router,        # текстовые команды без «/»
        naming.fallback_router,
        common.fallback_router,
    )
