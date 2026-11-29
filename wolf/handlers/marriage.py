"""Команды и кнопки брака."""
import html

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import content as C
from ..commands import command
from ..db import db
from ..game import marriage
from ..tg import Act, btn, kb, register, reply, respond, send
from ..util import GameError, fmt_time, now, tag

router = Router(name="marriage")


async def info_screen(uid: int):
    user, spouse = await db.read(marriage.info, uid)
    xp = user["marriage_xp"]
    level = marriage.level_for(xp)
    in_level = xp % C.MARRIAGE_XP_PER_LEVEL
    filled = 10 * in_level // C.MARRIAGE_XP_PER_LEVEL
    card = (f"Партнёр : {spouse}\nУровень : {level}\nОпыт    : {xp} XP\n"
            f"До след.: {in_level}/{C.MARRIAGE_XP_PER_LEVEL}\n[{'█' * filled}{'░' * (10 - filled)}]")
    text = (f"💍 <b>БРАК</b>\n<pre>{html.escape(card)}</pre>\nКоманды (нажмите — скопируется):\n"
            "<code>брак действия</code>\n<code>покормить партнёра</code>\n<code>развод</code>\n"
            "В походы тоже можно ходить вместе.")
    return text, kb([btn("💞 Действия в браке", uid, "marriage_actions")],
                    [btn("⬅ В профиль", uid, "profile")])


async def actions_screen(uid: int):
    user, cooldowns = await db.read(marriage.cooldowns, uid)
    level = marriage.level_for(user["marriage_xp"])
    bonus = C.MARRIAGE_ACTION_LEVEL_GROWTH_PERCENT * (level - 1)
    available, waits, locked = [], [], None
    for action_id, title, xp, _, unlock in C.MARRIAGE_ACTIONS:
        if level < unlock:
            locked = locked or (unlock, title)
        elif action_id in cooldowns and cooldowns[action_id] > now():
            waits.append((cooldowns[action_id] - now()).total_seconds())
        else:
            available.append(f"<code>{html.escape(title)}</code> +{round(xp * (1 + bonus / 100))}")
    lines = ["💍 <b>ДЕЙСТВИЯ В БРАКЕ</b>", "Нажмите на команду, скопируйте и отправьте в чат:", "",
             "<code>покормить партнёра</code>", *(available or ["Сейчас доступных действий нет."]), ""]
    if waits:
        lines.append(f"⏳ На перезарядке: {len(waits)} (ближайшее через {fmt_time(min(waits))})")
    if locked:
        lines.append(f"🔒 С {locked[0]} ур. брака: «{locked[1]}»")
    if bonus:
        lines.append(f"💞 Бонус пары: +{bonus}% к опыту")
    return "\n".join(lines).strip(), kb([btn("⬅ К браку", uid, "marriage")])


@command("жениться", "выйти замуж", "пожениться", "женюсь", "сделать предложение")
async def cmd_propose(message: Message, key: str):
    await register(message.from_user)
    uid = message.from_user.id
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if target is None or target.is_bot:
        raise GameError("Ответьте этим словом на сообщение того, кому хотите сделать предложение 💍")
    await register(target)
    ids = (uid, target.id)
    await db.write(ids, marriage.propose, uid, target.id)
    text = (f"💍 {tag(message.from_user.full_name, message.from_user.username)} делает вам предложение!\n"
            "Нажмите кнопку или напишите «принять» / «отклонить».")
    markup = kb([btn("💍 Принять", target.id, "marry", 1, uid),
                 btn("💔 Отклонить", target.id, "marry", 0, uid)])
    delivered = await send(message.bot, target.id, text, markup)
    if not delivered and message.chat.type != "private":
        delivered = await send(message.bot, message.chat.id, f"{target.full_name}, {text}", markup)
    if not delivered:
        await db.write(ids, marriage.decline, target.id, uid, False)
        raise GameError("Не удалось отправить предложение. Кольцо возвращено.")
    await reply(message, "💍 Предложение отправлено! Ожидайте ответа.")


@command("брак", "меню брака", "мой брак", "статус брака")
async def cmd_marriage(message: Message, key: str):
    user = await register(message.from_user)
    if not user["spouse_id"]:
        if message.reply_to_message:
            await cmd_propose(message, key)
            return
        raise GameError("Вы не состоите в браке. Ответьте «пожениться» на сообщение игрока.")
    await reply(message, *await info_screen(message.from_user.id), parse_mode="HTML")


@command("брак действия", "действия брака", "действия в браке")
async def cmd_actions(message: Message, key: str):
    await register(message.from_user)
    await reply(message, *await actions_screen(message.from_user.id), parse_mode="HTML")


@router.callback_query(Act("marriage", "marriage_actions"))
async def cb_marriage(callback: CallbackQuery, action: str):
    screen = info_screen if action == "marriage" else actions_screen
    text, markup = await screen(callback.from_user.id)
    await respond(callback, text, markup, parse_mode="HTML")


async def answer_proposal(uid: int, proposer: int, accepted: bool) -> str:
    if accepted:
        return await db.write((uid, proposer), marriage.accept, uid, proposer)
    await db.write((uid, proposer), marriage.decline, uid, proposer)
    return "💔 Предложение отклонено."


@router.callback_query(Act("marry"))
async def cb_marry(callback: CallbackQuery, args: list):
    await respond(callback, await answer_proposal(callback.from_user.id, int(args[1]), args[0] == "1"))


@command("принять", "принять предложение", "согласна", "согласен",
         "отклонить", "отклонить предложение", "отказать", "не согласна", "не согласен")
async def cmd_answer(message: Message, key: str):
    user = await register(message.from_user)
    if user["pending_marriage_from"]:  # иначе это обычная фраза в чате
        await reply(message, await answer_proposal(
            message.from_user.id, user["pending_marriage_from"], key.startswith(("принять", "соглас"))))


@command("развод", "разводимся", "развестись")
async def cmd_divorce(message: Message, key: str):
    user = await register(message.from_user)
    uid, spouse = message.from_user.id, user["spouse_id"] or 0
    await db.write((uid, spouse), marriage.divorce, uid, spouse)
    await reply(message, "💔 Вы развелись.")


@command("покормить партнера")
async def cmd_feed_partner(message: Message, key: str):
    user = await register(message.from_user)
    uid, spouse = message.from_user.id, user["spouse_id"] or 0
    full = await db.write((uid, spouse), marriage.feed_partner, uid, spouse)
    await reply(message, f"🍖 Вы покормили питомца вашей пары! Сытость {full}%")


@command(*marriage.ACTIONS_BY_TITLE)
async def cmd_action(message: Message, key: str):
    user = await register(message.from_user)
    uid, spouse = message.from_user.id, user["spouse_id"]
    if spouse:  # не в браке — это обычная фраза в чате
        await reply(message, await db.write((uid, spouse), marriage.perform, uid, spouse, key))
