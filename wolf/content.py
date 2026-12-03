"""Игровые данные и баланс. Здесь меняются цены, добыча, места, задания."""
from dataclasses import dataclass

HOUR = 3600
DAY = 24 * HOUR

# ---------- Питомец ----------
PET_DEFAULT_WEIGHT = 20.0          # потолка веса нет
PET_MAX_LEVEL = 70
XP_PER_LEVEL = 130
PET_NAME_MAX = 24
SATIETY_DECAY_PER_HOUR = 2
STARVE_GRACE_MIN_SEC, STARVE_GRACE_MAX_SEC = 48 * HOUR, 96 * HOUR
LOW_SATIETY_THRESHOLD = 30
LOW_SATIETY_PENALTY_PERCENT = 70

FEED_COOKED_MEAT_COST = 1
FEED_SATIETY_GAIN = 100
FEED_MAX_SATIETY = 99
FEED_WEIGHT_GAIN = (0.5, 1.2)
PARTNER_FEED_MAX_SATIETY = 70

RENAME_COST_RUNES = 50
REVIVE_COST_RUNES = 100
BONUS_COOLDOWN_SEC = DAY

# ---------- Костёр ----------
CAMPFIRE_WOOD_COST = (1, 2)        # целые дрова
CAMPFIRE_WOOD_MIN = 0.01           # (старые дробные остатки всё ещё можно сжечь)
CAMPFIRE_MEAT_COST = 1
CAMPFIRE_COOK_SECONDS = 20 * 60


# ---------- Места для походов ----------
@dataclass(frozen=True)
class Location:
    key: str                       # хранится в базе и пишется командой в чат
    title: str
    icon: str
    seconds: int
    min_level: int
    xp: tuple[int, int]
    weight_loss: tuple[float, float]
    ambush: float                  # шанс нападения стаи
    # добыча: ресурс -> (шанс, минимум, максимум); firewood — дробный
    loot: dict
    back: str                      # «вернулся ...»


LOOT_MIN = 2                       # минимум любой найденной добычи (после всех штрафов)

LOCATIONS = {loc.key: loc for loc in (
    Location("лес", "Лес", "🌲", 90 * 60, 1, (5, 20), (0.15, 0.35), 0.12, {
        "firewood": (1.0, 2, 4), "bones": (1.0, 2, 4), "raw_meat": (1.0, 2, 3)}, "из леса"),
    Location("охота", "Охота", "🏹", 60 * 60, 1, (15, 40), (0.25, 0.55), 0.12, {
        "raw_meat": (1.0, 3, 5), "bones": (1.0, 2, 4)}, "с охоты"),
    Location("река", "Река", "🎣", 45 * 60, 1, (5, 15), (0.10, 0.25), 0.05, {
        "raw_meat": (1.0, 2, 4), "firewood": (1.0, 2, 3), "bones": (1.0, 2, 3)}, "с реки"),
    Location("болото", "Болото", "🐸", 90 * 60, 3, (10, 30), (0.20, 0.40), 0.12, {
        "firewood": (1.0, 3, 5), "bones": (1.0, 2, 5), "potion": (0.12, 1, 1)}, "с болота"),
    Location("горы", "Горы", "⛰", 2 * HOUR, 5, (20, 45), (0.30, 0.60), 0.15, {
        "bones": (1.0, 3, 5), "firewood": (1.0, 2, 4), "runes": (1.0, 2, 5)}, "с гор"),
    Location("пещера", "Пещера", "🕳", 3 * HOUR, 10, (25, 55), (0.30, 0.60), 0.18, {
        "bones": (1.0, 3, 5), "keys": (1.0, 2, 4), "runes": (1.0, 3, 6)}, "из пещеры"),
    Location("руины", "Древние руины", "🏛", 4 * HOUR, 20, (40, 80), (0.40, 0.70), 0.20, {
        "runes": (1.0, 4, 9), "keys": (1.0, 3, 5), "larets": (0.02, 1, 1)}, "из руин"),
)}

AMBUSH_BONES_COST = 3
AMBUSH_DEATH_CHANCE_IF_FAIL = 0.05
AMBUSH_EXTRA_WEIGHT_LOSS_DEFENDED = 0.1
AMBUSH_EXTRA_WEIGHT_LOSS_FLED = 0.25

JOINT_XP_BONUS_PERCENT = 20
JOINT_SPEED_BONUS_PERCENT = 30
JOINT_LOOT_BONUS_PERCENT = 30
JOINT_PROPOSAL_TTL_SEC = 10 * 60

# ---------- Бои ----------
FIGHT_DURATION_SECONDS = 30 * 60
FIGHT_CHALLENGE_TIMEOUT_SECONDS = 5 * 60
FIGHT_ACTIVITY = "бой"
FIGHT_CHALLENGE_ACTIVITY = "вызов_боя"

# ---------- Зелья ----------
POTION_STRENGTH_BONUS_PERCENT = 50
POTION_SPEED_BONUS_PERCENT = 50
POTION_LOOT_BONUS_PERCENT = 50
POTION_COOKING_OUTPUT = 2

POTIONS = {
    "strength": {"title": "Зелье силы", "icon": "💪", "price": 15,
                 "desc": f"+{POTION_STRENGTH_BONUS_PERCENT}% к силе в ближайшем бою"},
    "speed": {"title": "Зелье скорости", "icon": "🏃", "price": 12,
              "desc": f"-{POTION_SPEED_BONUS_PERCENT}% времени похода"},
    "loot": {"title": "Зелье добычи", "icon": "🎒", "price": 18,
             "desc": f"+{POTION_LOOT_BONUS_PERCENT}% добычи из ближайшего похода"},
    "cooking": {"title": "Зелье жарки", "icon": "🔥", "price": 10,
                "desc": f"Мгновенно жарит мясо без дров (1 🥩 → {POTION_COOKING_OUTPUT} 🍖)"},
}

# ---------- Магазин ----------
RING_COST_DOLLARS = 20

# ---------- Лабиринт ----------
MAZE_KEY_COST = 1
MAZE_STEPS_TO_WIN = 7
MAZE_MAX_MISTAKES = 3
MAZE_DIRECTIONS = {"left": "⬅️ Влево", "straight": "⬆️ Прямо", "right": "➡️ Вправо"}
MAZE_HINT_TRUTH_CHANCE = 0.75
MAZE_HINTS = {
    "left": "🌬 Слева тянет свежим воздухом",
    "straight": "👣 Прямо слышны отзвуки шагов",
    "right": "🕯 Справа мерцает слабый свет",
}
MAZE_WIN_RUNES = (8, 14)
MAZE_STEP_BONUS_CHANCE = 0.15
MAZE_STEP_BONUS_RUNES = (1, 2)
MAZE_CONSOLATION_STEPS_PER_RUNE = 3
MAZE_LARETS_DROP_CHANCE = 0.03

# ---------- Брак ----------
MARRIAGE_XP_PER_LEVEL = 500
MARRIAGE_ACTION_LEVEL_GROWTH_PERCENT = 5
SHORT = int(3.28 * HOUR)

# ---------- Ранги: (мин. уровень волка, название) ----------
RANKS = [
    (1, "🐾 Щенок"), (10, "🐺 Волчонок"), (20, "🐺 Молодой волк"), (30, "🐺 Волк стаи"),
    (40, "🐺 Матёрый волк"), (50, "🩸 Альфа"), (60, "👑 Вожак стаи"), (70, "🌟 Легенда леса"),
]

# ---------- Ресурсы ----------
USER_RESOURCES = ("dollars", "keys", "runes", "xp", "rings", "larets")
PET_RESOURCES = ("firewood", "raw_meat", "cooked_meat", "bones", "weight")
RESOURCES = {  # код: (значок, название в родительном падеже)
    "dollars": ("💵", "долларов"), "keys": ("🔑", "ключей"), "runes": ("🀄", "рун"),
    "xp": ("⭐", "опыта"), "rings": ("💍", "колец"), "larets": ("🎁", "ларцов"),
    "marriage_xp": ("💞", "опыта брака"), "firewood": ("🪵", "дров"), "raw_meat": ("🥩", "мяса"),
    "cooked_meat": ("🍖", "готового мяса"), "weight": ("⚖️", "веса (кг)"), "bones": ("🦴", "косточек"),
}

DAILY_QUEST_COUNT = 3
QUESTS = {
    "feed_pet": {"target": 1, "title": "Покормить волка", "reward": dict(xp=5)},
    "send_forest": {"target": 1, "title": "Отправить питомца в лес", "reward": dict(xp=5)},
    "send_hunt": {"target": 1, "title": "Отправить питомца на охоту", "reward": dict(xp=5)},
    "use_bonus": {"target": 1, "title": "Забрать ежедневный бонус", "reward": dict(keys=5)},
    "cook_meat": {"target": 2, "title": "Приготовить 2 порции мяса на костре", "reward": dict(keys=3)},
    "hunt_3_times": {"target": 3, "title": "Отправиться на охоту 3 раза", "reward": dict(keys=10)},
    "collect_bones_5": {"target": 5, "title": "Найти 5 косточек", "reward": dict(xp=3)},
    "win_fight": {"target": 1, "title": "Победить в бою", "reward": dict(runes=5)},
    "pet_level_up": {"target": 1, "title": "Повысить уровень питомца", "reward": dict(xp=5)},
}

# ---------- Скины ----------
# цена в долларах; file_id стикеров заданы вручную
SKINS = {
    "Wolf": 0,
    "Один": 150,
    "Тор": 130,
    "Фрейр": 100,
    "Фрейя": 100,
    "Локи": 120,
}
SKIN_STICKERS = {
    "Wolf": "CAACAgIAAx0Ee2bdnQABNcwaap0JagGHMXqGP6dQJK_lKfhBSCoAAkiAAAIlfgFIYjX7VvIKYBw9BA",
    "Тор": "CAACAgIAAxUAAWqqM8Uso7KyQfrtAjCRTsqCZ6seAALqfwACxL0wSf22fDTaL2B3PQQ",
    "Фрейр": "CAACAgIAAx0Cdw_nLgABHERZaqVgjbNEOJ5ZelBBi1y78ZP-E2cAArB0AAIsLEBJRR7-KmJFyk49BA",
    "Фрейя": "CAACAgIAAx0Cdw_nLgABHERaaqVgr_6m8SRRSyWK0poBsTyuCocAAkWBAAIp-0hJMUg9hS2r5rE9BA",
    "Один": "CAACAgIAAxUAAWqqM8W2wdnCm8NFAlyGkdnYhjb5AAJbdQACoGfxSUl3bi0kHvzUPQQ",
    "Локи": "CAACAgIAAx0Edw_nLgABHDZkaqAHghRh43h1OV8wj6XH9XRSgTcAAmOJAAKUSpFJOQ4uoBJW7lo9BA",
}

# ---------- Ларец ----------
LARETS_OPEN_KEY_COST = 3
LARETS_PRIZES = [
    {"label": "2 🧪 зелья силы", "weight": 25, "grant": {"potion": ("strength", 2)}},
    {"label": "2 🧪 зелья скорости", "weight": 15, "grant": {"potion": ("speed", 2)}},
    {"label": "2 🧪 зелья добычи", "weight": 15, "grant": {"potion": ("loot", 2)}},
    {"label": "6 🀄 рун", "weight": 15, "grant": {"runes": 6}},
    {"label": "1 💍 кольцо", "weight": 8, "grant": {"rings": 1}},
    {"label": "18 🀄 рун", "weight": 4, "grant": {"runes": 18}},
    {"label": "30 🀄 рун + 1 💍 кольцо", "weight": 2, "grant": {"runes": 30, "rings": 1}},
    {"label": "🎭 Эксклюзивный скин «Счастливчик»", "weight": 1, "grant": {"skin": "Счастливчик"}},
]

# ---------- Действия в браке: (id, название, XP, кулдаун сек, уровень брака) ----------
MARRIAGE_ACTIONS = [
    ("compliment", "Сделать комплимент", 5, SHORT, 1),
    ("hug", "Крепко обнять", 7, SHORT, 1),
    ("flower", "Подарить цветок", 10, SHORT, 1),
    ("dinner", "Приготовить ужин", 15, SHORT, 1),
    ("movie", "Посмотреть фильм", 18, SHORT, 1),
    ("walk_stars", "Прогуляться под звёздами", 20, SHORT, 1),
    ("massage", "Сделать массаж", 25, SHORT, 1),
    ("gift", "Сделать подарок", 30, SHORT, 1),
    ("memories", "Вспомнить прошлое", 35, SHORT, 1),
    ("trip", "Устроить поездку", 40, SHORT, 1),
    ("poem", "Написать стих", 45, SHORT, 1),
    ("tradition", "Создать традицию", 50, SHORT, 1),
    ("plan_future", "Спланировать будущее", 60, SHORT, 1),
    ("vow", "Написать клятву", 75, SHORT, 1),
    ("talisman", "Создать талисман", 100, SHORT, 1),
    ("stargaze", "Наблюдать за звездами", 120, SHORT, 1),
    ("dance", "Танцевать вдвоем", 150, SHORT, 1),
    ("ruins", "Исследовать руины", 180, SHORT, 1),
    ("secret", "Поделиться секретом", 220, SHORT, 1),
    ("time_capsule", "Создать капсулу времени", 250, SHORT, 1),
    ("shelter", "Построить укрытие", 300, SHORT, 1),
    ("name_star", "Назвать звезду", 350, SHORT, 1),
    ("melody", "Сочинить мелодию", 400, int(6.5 * DAY), 2),
    ("plant_tree", "Посадить древо", 450, 7 * DAY, 3),
    ("eternal_promise", "Дать вечное обещание", 500, 8 * DAY, 4),
    ("world_map", "Создать карту мира", 600, 9 * DAY, 5),
    ("forge_rings", "Выковать кольца", 700, 10 * DAY, 6),
    ("riddle_ages", "Разгадать загадку веков", 800, 11 * DAY, 7),
    ("tame_beast", "Приручить зверя", 900, 12 * DAY, 8),
    ("find_artifact", "Найти артефакт", 1000, 14 * DAY, 9),
    ("draw_constellation", "Нарисовать созвездие", 1250, 16 * DAY, 10),
    ("calm_storm", "Усмирить бурю", 1500, 18 * DAY, 11),
    ("rewrite_fate", "Переписать судьбу", 1750, 20 * DAY, 12),
    ("create_legend", "Создать легенду", 2000, 25 * DAY, 13),
    ("reach_harmony", "Достичь гармонии", 2500, 30 * DAY, 14),
]

# ---------- РП-команды ----------
RP_ACTIONS = {
    "обнять": ("нежно обнял(а)", "🤗"),
    "поцеловать": ("поцеловал(а)", "😘"),
    "пнуть": ("пнул(а)", "🦵"),
    "ударить": ("ударил(а)", "👊"),
    "погладить": ("погладил(а) по голове", "🥰"),
    "укусить": ("укусил(а)", "😬"),
    "толкнуть": ("толкнул(а)", "🤜"),
    "напугать": ("напугал(а)", "😱"),
    "поддержать": ("поддержал(а) добрым словом", "🤝"),
    "подмигнуть": ("подмигнул(а)", "😉"),
    "потанцевать": ("пригласил(а) на танец", "💃"),
    "пожать руку": ("пожал(а) руку", "🤝"),
    "щелкнуть": ("щёлкнул(а) по носу", "👆"),
    "ущипнуть": ("ущипнул(а)", "🤏"),
    "поцарапать": ("поцарапал(а)", "🐾"),
    "облизать": ("облизал(а)", "😝"),
    "кинуть тортом": ("кинул(а) тортом в", "🎂"),
    "похвалить": ("похвалил(а)", "👏"),
    "утешить": ("утешил(а)", "🫂"),
    "разбудить": ("разбудил(а)", "⏰"),
}
