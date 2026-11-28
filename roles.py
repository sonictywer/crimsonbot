from __future__ import annotations

import re

ROLE_RE = re.compile(r"^\s*Ты\s*[—–\-−]+\s*(?P<role>.+?)\s*[!！.]*\s*$", re.IGNORECASE)

_ROLES: dict[str, tuple[str, ...]] = {
    "👨🏻‍💻 Хакер": ("хакер",),
    "👨🏻‍🦰 Бомж": ("бомж",),
    "👨🏼‍🌾 Мирный житель": ("мж", "мирный", "мирный житель"),
    "👩‍⚕️ Доктор": ("док", "доктор"),
    "👩🏻‍⚕️ SOДоктор": ("содок", "содоктор", "soдок", "sодок", "soдоктор", "sодоктор", "so док", "со док", "so доктор", "со доктор"),
    "👮🏻‍♀️ Сержант": ("сержант",),
    "💣 Камикадзе": ("камикадзе",),
    "📸 Папарацци": ("папарацци",),
    "🕵🏻‍♂️ Комиссар": ("ком", "комиссар"),
    "🦎 Хамелеон": ("хамелеон",),
    "🧙🏻‍♀️ Ведьма": ("ведьма",),
    "⭐️ Генерал": ("генерал",),
    "👷🏻‍♂️ Шахтёр": ("шахтер",),
    "💂🏻 Охрана": ("охрана",),
    "🧝🏻‍♀️ Принц": ("принц",),
    "🙇🏻‍♂️ Вор": ("вор",),
    "👨🏻‍💼 Адвокат": ("адвокат",),
    "🕴 Дон": ("дон",),
    "🤵🏻 Мафия": ("маф", "мафия"),
    "👨🏻‍🎤 Специалист": ("специалист",),
    "👨🏻‍🦱 Детектив": ("детектив",),
    "🙍🏻‍♂️ Заключённый": ("заключенный",),
    "🦦 Крот": ("крот",),
    "👨‍🔬 Химик": ("химик",),
    "🔪 Маньяк": ("маньяк",),
    "🔮 Воскрешатель": ("воскрешатель",),
    "🧚🏻‍♀️ Ангел": ("ангел",),
    "👨🏻‍🦲 Дурак": ("дурак",),
    "💂 Киллер": ("киллер",),
    "🦹🏻‍♂️ Босс": ("босс",),
    "🥷 СУПЕР Ниндзя": ("супер ниндзя", "суперниндзя"),
    "🥷 Ниндзя": ("ниндзя",),
    "🥷🏻 Убийца": ("убийца",),
    "👻 Дух": ("дух",),
    "🤡 Джокер": ("джокер",),
    "⚔️ Самурай": ("самурай",),
    "💃🏼 Любовница": ("любовница",),
}

ALIASES: dict[str, str] = {key: role for role, keys in _ROLES.items() for key in keys}


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_full(text: str) -> str | None:
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = ROLE_RE.match(line)
        if not match:
            return None
        role = _squash(match.group("role")).rstrip("!！. ")
        if not re.search(r"[A-Za-zА-Яа-яЁё]", role) or len(role) > 60:
            return None
        return role
    return None


def normalize_key(text: str) -> str:
    return _squash(text).lower().replace("ё", "е").strip("!.?, ")


def _lookup(key: str, extra: dict[str, str] | None) -> str | None:
    if extra and key in extra:
        return extra[key]
    return ALIASES.get(key)


def parse_alias(text: str, extra: dict[str, str] | None = None) -> str | None:
    key = normalize_key(text)
    role = _lookup(key, extra)
    if role:
        return role
    match = re.fullmatch(r"(.+?)\s*-\s*(\d+)", key)
    if match:
        base = _lookup(match.group(1).strip(), extra)
        if base:
            return f"{base}-{match.group(2)}"
    return None


def parse_new_role(raw: str) -> tuple[str, list[str]] | None:
    body, _, extra = raw.partition("|")
    role = _squash(body)
    letter = re.search(r"[A-Za-zА-Яа-яЁё]", role)
    if not role or len(role) > 60 or not letter:
        return None
    keys = [normalize_key(role[letter.start():])]
    keys += [normalize_key(x) for x in extra.split(",")]
    out: list[str] = []
    for key in keys:
        if key and len(key) <= 40 and key not in out:
            out.append(key)
    if not out:
        return None
    return role, out
