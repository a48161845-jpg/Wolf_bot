"""Ежедневный бонус, лабиринт и ларец."""
import random

from .. import content as C
from ..db import Tx
from ..util import GameError, fmt_time, now, parse_time
from . import inventory, quests, users


def claim_bonus(tx: Tx, user_id: int) -> str:
    user = users.ensure_user(tx, user_id)
    if user["last_bonus"]:
        passed = (now() - parse_time(user["last_bonus"])).total_seconds()
        if passed < C.BONUS_COOLDOWN_SEC:
            raise GameError(f"⏳ Бонус уже забран. Возвращайтесь через "
                            f"{fmt_time(C.BONUS_COOLDOWN_SEC - passed)}")
    reward = dict(xp=3, keys=5, runes=random.randint(1, 5))
    users.give(tx, user_id, **reward)
    users.set_user(tx, user_id, last_bonus=now().isoformat())
    quests.progress(tx, user_id, "use_bonus")
    return (f"🌸 Бонус\n\nНачислено:\n✨ +{reward['xp']} XP игроку\n"
            f"🔑 +{reward['keys']} ключей\n🀄 +{reward['runes']} рун")


# ---------- лабиринт ----------
# maze_correct хранит "верное направление|подсказка"

def _roll_step() -> str:
    correct = random.choice(list(C.MAZE_DIRECTIONS))
    if random.random() < C.MAZE_HINT_TRUTH_CHANCE:
        return f"{correct}|{correct}"
    return f"{correct}|{random.choice([d for d in C.MAZE_DIRECTIONS if d != correct])}"


def _parse_step(value: str | None) -> tuple[str, str]:
    correct, _, hint = (value or _roll_step()).partition("|")
    if correct not in C.MAZE_DIRECTIONS:
        correct = random.choice(list(C.MAZE_DIRECTIONS))
    return correct, hint if hint in C.MAZE_DIRECTIONS else correct


def _view(progress: int, mistakes: int, step: str, note: str = "") -> str:
    path = "🟩" * progress + "⬜" * max(0, C.MAZE_STEPS_TO_WIN - progress)
    lives = "❤️" * max(0, C.MAZE_MAX_MISTAKES - mistakes) + "🖤" * mistakes
    lines = ["🔑 ЛАБИРИНТ", "————————————",
             f"Путь: {path}  ({progress}/{C.MAZE_STEPS_TO_WIN})", f"Жизни: {lives}", ""]
    if note:
        lines += [note, ""]
    lines += [f"💡 {C.MAZE_HINTS[_parse_step(step)[1]]}", "(подсказка не всегда верна)", "",
              "Куда пойдёт ваш волк?"]
    return "\n".join(lines)


def _reset(tx: Tx, user_id: int):
    users.set_user(tx, user_id, maze_active=0, maze_progress=0, maze_mistakes=0, maze_correct=None)


def maze_open(tx: Tx, user_id: int) -> str:
    user = users.ensure_user(tx, user_id)
    if user["maze_active"]:
        return _view(user["maze_progress"], user["maze_mistakes"], user["maze_correct"])
    users.spend(tx, user_id, f"Нужен хотя бы {C.MAZE_KEY_COST} ключ 🔑", keys=C.MAZE_KEY_COST)
    step = _roll_step()
    users.set_user(tx, user_id, maze_active=1, maze_progress=0, maze_mistakes=0, maze_correct=step)
    return _view(0, 0, step)


def maze_quit(tx: Tx, user_id: int) -> str:
    if not users.ensure_user(tx, user_id)["maze_active"]:
        raise GameError("Лабиринт уже закончен.")
    _reset(tx, user_id)
    return "🏳 Вы покинули лабиринт. Ключ потрачен — в следующий раз повезёт больше!"


def maze_move(tx: Tx, user_id: int, direction: str) -> tuple[str, bool]:
    """Возвращает (текст экрана, окончена ли игра)."""
    user = users.ensure_user(tx, user_id)
    if not user["maze_active"]:
        raise GameError("Сначала начните лабиринт (🔑 Лабиринт)")
    correct = direction == _parse_step(user["maze_correct"])[0]
    progress = user["maze_progress"] + correct
    mistakes = user["maze_mistakes"] + (not correct)
    if progress >= C.MAZE_STEPS_TO_WIN:
        runes = random.randint(*C.MAZE_WIN_RUNES)
        _reset(tx, user_id)
        users.give(tx, user_id, runes=runes)
        text = f"🎉 ЛАБИРИНТ ПРОЙДЕН!\n\nВы нашли выход и главный приз:\n🏆 +{runes}🀄"
        if random.random() < C.MAZE_LARETS_DROP_CHANCE:
            users.give(tx, user_id, larets=1)
            text += "\n\n🎁 Невероятная удача — среди стен лабиринта вы нашли ЛАРЕЦ!"
        return text, True
    if mistakes >= C.MAZE_MAX_MISTAKES:
        _reset(tx, user_id)
        consolation = progress // C.MAZE_CONSOLATION_STEPS_PER_RUNE
        users.give(tx, user_id, runes=consolation)
        prize = f"Утешительный приз: +{consolation} 🀄\n" if consolation else ""
        return (f"💀 Лабиринт провален — жизни закончились (пройдено: {progress}/"
                f"{C.MAZE_STEPS_TO_WIN}).\n{prize}Попробуйте ещё раз!"), True
    note = "✅ Верно! Вы продвинулись вперёд." if correct \
        else "❌ Тупик! Вы потеряли жизнь, а проходы изменились."
    if correct and random.random() < C.MAZE_STEP_BONUS_CHANCE:
        bonus = random.randint(*C.MAZE_STEP_BONUS_RUNES)
        users.give(tx, user_id, runes=bonus)
        note += f"\n✨ По пути найдено +{bonus} 🀄"
    step = _roll_step()  # путь меняется после каждого шага
    users.set_user(tx, user_id, maze_progress=progress, maze_mistakes=mistakes, maze_correct=step)
    return _view(progress, mistakes, step, note), False


# ---------- ларец ----------

def larets_open(tx: Tx, user_id: int):
    """Оплата открытия. Оплаченный, но не выбранный ларец не пропадает."""
    user = users.ensure_user(tx, user_id)
    if user["larets_pending"]:
        return
    if user["larets"] < 1:
        raise GameError("У вас нет ларцов.")
    users.spend(tx, user_id, f"Нужно {C.LARETS_OPEN_KEY_COST} 🔑 ключей.",
                larets=1, keys=C.LARETS_OPEN_KEY_COST)
    users.give(tx, user_id, larets_pending=1)


def larets_pick(tx: Tx, user_id: int) -> str:
    users.spend(tx, user_id, "Этот ларец уже открыт.", larets_pending=1)
    prize = random.choices(C.LARETS_PRIZES, weights=[p["weight"] for p in C.LARETS_PRIZES])[0]
    for kind, value in prize["grant"].items():
        if kind == "potion":
            inventory.add_potion(tx, user_id, *value)
        elif kind == "skin":
            inventory.grant_skin(tx, user_id, value)
        else:
            users.give(tx, user_id, **{kind: value})
    return f"🎁 Вы открыли ларец!\n\nВыпало: {prize['label']} 🎉"
