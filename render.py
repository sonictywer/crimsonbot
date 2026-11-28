from __future__ import annotations

import html
import re
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

PH = "{ник}"
esc = html.escape

TOGGLES: list[tuple[str, str]] = [
    ("auto_start", "Автостарт по первой роли"),
    ("auto_clear", "Автоочистка для нового раунда"),
    ("auto_pin", "Закреплять списки"),
    ("auto_go_full", "Авто-.go, когда список заполнен"),
    ("mention", "Упоминать в напоминании"),
    ("repeat", "Повторять напоминание"),
]
TOGGLE_KEYS = {k for k, _ in TOGGLES}


def B(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


def tag_preview(tag: str) -> str:
    return tag.replace(PH, "ник")


def normalize_tag(text: str) -> str | None:
    text = text.strip()
    if not text or len(text) > 64:
        return None
    if PH in text:
        return text
    new, count = re.subn(r"(?<!\w)ник(?!\w)", PH, text, count=1, flags=re.IGNORECASE)
    if not count:
        new, count = re.subn(r"ник", PH, text, count=1, flags=re.IGNORECASE)
    return new if count else None


def clean_nick(name: str, tag: str) -> str:
    pre, _, suf = tag.partition(PH)
    pre, suf = pre.strip(), suf.strip()
    n = name.strip()
    if pre and n.startswith(pre):
        n = n[len(pre):]
    if suf and n.endswith(suf):
        n = n[: -len(suf)]
    return n.strip() or name.strip()


def players_from_text(text: str | None, tag: str) -> list[dict[str, Any]]:
    if not text:
        return []
    pre, _, suf = tag.partition(PH)
    pre, suf = pre.strip(), suf.strip()
    if not pre and not suf:
        return []
    pattern = (re.escape(pre) + r"\s*" if pre else "") + r"(.+?)" + (
        r"\s*" + re.escape(suf) if suf else r"\s*$"
    )
    rx = re.compile(pattern)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in text.splitlines():
        m = rx.search(line)
        if not m:
            continue
        nick = m.group(1).strip()
        if nick and norm(nick) not in seen:
            seen.add(norm(nick))
            out.append({"uid": None, "nick": nick})
    return out


def role_nicks(st: dict[str, Any]) -> set[str]:
    return {norm(r["nick"]) for r in st["roles"].values()}


def submitted(st: dict[str, Any], player: dict[str, Any]) -> bool:
    if player.get("uid") is not None and str(player["uid"]) in st["roles"]:
        return True
    return norm(player["nick"]) in role_nicks(st)


def missing_players(st: dict[str, Any], players: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [p for p in players if not submitted(st, p)]


def target(st: dict[str, Any]) -> int:
    return len(st["players"]) if st["players"] else int(st["settings"]["max_players"])


def is_complete(st: dict[str, Any]) -> bool:
    if not st["roles"]:
        return False
    if st["players"]:
        return all(submitted(st, p) for p in st["players"])
    return len(st["roles"]) >= int(st["settings"]["max_players"])


def ordered_entries(st: dict[str, Any]) -> list[tuple[str, str, int | None]]:
    roles = st["roles"]
    out: list[tuple[str, str, int | None]] = []
    used: set[str] = set()
    for p in st["players"]:
        key = None
        if p.get("uid") is not None and str(p["uid"]) in roles:
            key = str(p["uid"])
        else:
            for k, r in roles.items():
                if k not in used and norm(r["nick"]) == norm(p["nick"]):
                    key = k
                    break
        if key is not None and key not in used:
            out.append((roles[key]["nick"], roles[key]["role"], roles[key].get("uid")))
            used.add(key)
    for key, r in roles.items():
        if key not in used:
            out.append((r["nick"], r["role"], r.get("uid")))
    return out


def mention(p: dict[str, Any], use_links: bool) -> str:
    if use_links and p.get("uid") is not None:
        return f'<a href="tg://user?id={p["uid"]}">{esc(p["nick"])}</a>'
    return f"<b>{esc(p['nick'])}</b>"


def roles_text(st: dict[str, Any], final: bool) -> str:
    entries = ordered_entries(st)
    count = len(entries)
    total = max(target(st), count)
    head = f"<b>Роли</b> · {count}/{total}" if total else f"<b>Роли</b> · {count}"
    if not final:
        head += " · сбор идёт"
    lines = [head, ""]
    for i, (nick, role, uid) in enumerate(entries, 1):
        name = f'<a href="tg://user?id={uid}">{esc(nick)}</a>' if uid is not None else f"<b>{esc(nick)}</b>"
        line = f"{i}. {name} — {esc(role)}"
        if uid is not None and st["roles"].get(str(uid), {}).get("dead"):
            line = f"<s>{line}</s>"
        lines.append(line)
    counts: dict[str, int] = {}
    for _, role, _uid in entries:
        counts[role] = counts.get(role, 0) + 1
    if counts:
        summary = " · ".join(f"{esc(r)} ×{c}" if c > 1 else esc(r) for r, c in counts.items())
        lines += ["", f"<i>{summary}</i>"]
    return "\n".join(lines)


def missing_text(st: dict[str, Any], missing: list[dict[str, Any]], total: int) -> str:
    done = len(st["roles"])
    use_links = bool(st["settings"]["mention"])
    head = "<b>Не скинули роли</b>"
    lines = [f"{head} ({len(missing)}):", ""]
    for p in missing:
        lines.append(f"• {mention(p, use_links)}")
    lines += ["", f"Скинули: {done}/{total}"]
    return "\n".join(lines)


def settings_text(st: dict[str, Any]) -> str:
    s = st["settings"]
    return "\n".join([
        "<b>Настройки</b>",
        "",
        f"Игроков в игре: <b>{s['max_players']}</b>",
        f"Приписка к нику: <code>{esc(tag_preview(s['tag']))}</code>",
        "",
        "<i>Ждём всех из списка, вызванного через .spisok. Если его нет — "
        "из закрепа с припиской, иначе — заданное число игроков.</i>",
    ])


_TAGS = r"(?:<[^>]+>\s*)*"
SP_SLOT_RE = re.compile(rf"^(?P<pre>{_TAGS})(?P<num>\d+)\.\s*(?P<post>{_TAGS})$")
CAP_SLOT_RE = re.compile(rf"^(?P<pre>{_TAGS})(?:(?P<num>\d+)\.\s*)?@\s*(?P<post>{_TAGS})$")


def is_captain_key(key: str) -> bool:
    return key == "0" or key.startswith("c")

def _line_slot(idx: int, line: str):
    s = line.strip()
    m = CAP_SLOT_RE.match(s)
    if m:
        return f"c{idx}", m
    m = SP_SLOT_RE.match(s)
    if m:
        return m.group("num"), m
    return None


def parse_sp_template(text: str) -> dict[str, Any]:
    lines = text.split("\n")
    slots: dict[str, dict[str, Any] | None] = {}
    for idx, line in enumerate(lines):
        res = _line_slot(idx, line)
        if res:
            slots[res[0]] = None
    return {"lines": lines, "slots": slots}


def ensure_slots(entry: dict[str, Any]) -> dict[str, Any]:
    for idx, line in enumerate(entry["lines"]):
        res = _line_slot(idx, line)
        if res and res[0] not in entry["slots"]:
            entry["slots"][res[0]] = None
    return entry


def captain_keys(entry: dict[str, Any]) -> list[str]:
    keys = [k for k in entry["slots"] if is_captain_key(k)]
    return sorted(keys, key=lambda k: -1 if k == "0" else int(k[1:]))


def sp_text(entry: dict[str, Any], number: str) -> str:
    total = len(entry["slots"])
    done = sum(1 for v in entry["slots"].values() if v)
    out: list[str] = []
    seen: set[str] = set()
    for idx, line in enumerate(entry["lines"]):
        res = _line_slot(idx, line)
        if res and res[0] in seen:
            res = None
        elif res:
            seen.add(res[0])
        data = entry["slots"].get(res[0]) if res else None
        if res and data:
            key, m = res
            num = m.group("num")
            if is_captain_key(key):
                if data.get("user"):
                    who = "@" + esc(data["user"])
                elif data.get("uid"):
                    who = f'<a href="tg://user?id={data["uid"]}">{esc(data["nick"])}</a>'
                else:
                    who = esc(data["nick"])
                body = (f"{num}. " if num else "") + who
            else:
                uid = data.get("uid")
                name = f'<a href="tg://user?id={uid}">{esc(data["nick"])}</a>' if uid else esc(data["nick"])
                body = f"{num}. {name}"
            out.append(f"{m.group('pre')}{body}{m.group('post')}")
        else:
            out.append(line)
    head = f"<b>Список №{number}</b> · {done}/{total}\n\n"
    return head + "\n".join(out)


def sp_roster(entry: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, line in enumerate(entry["lines"]):
        res = _line_slot(idx, line)
        if not res or res[0] in seen:
            continue
        seen.add(res[0])
        data = entry["slots"].get(res[0])
        if data:
            out.append({"uid": data.get("uid"), "nick": data["nick"]})
    return out


def sp_full(entry: dict[str, Any]) -> bool:
    return bool(entry["slots"]) and all(entry["slots"].values())


def sp_kb(entry: dict[str, Any], number: str) -> InlineKeyboardMarkup:
    row = [B("Играю", f"sp:{number}:join"), B("Не", f"sp:{number}:leave")]
    if captain_keys(entry):
        row.append(B("Кэп", f"sp:{number}:cap"))
    return kb([row])


def sp_list_overview(lists: dict[str, Any]) -> str:
    lines = ["Братуха, короче смотри, номера которые заняты списком:"]
    if not lists:
        lines.append("Пусто.")
    for n in sorted(lists, key=int):
        link = lists[n].get("link")
        lines.append(f"{n}. {esc(link)}" if link else f"{n}. —")
    return "\n".join(lines)


def whitelist_text(whitelist: dict[str, Any]) -> str:
    lines = ["Ебланы в вле:"]
    if not whitelist:
        lines.append("Пусто.")
    for i, e in enumerate(whitelist.values(), 1):
        user = f"@{e['user']}" if e.get("user") else "—"
        uid = e["id"] if e.get("id") else "—"
        lines.append(f"{i}. {esc(user)} | {esc(e.get('name') or '—')} | {uid}")
    return "\n".join(lines)


def help_kb(active: str | None = None) -> InlineKeyboardMarkup:
    items = [("sp", "Списки"), ("wl", "Вл"), ("roles", "Роли"), ("other", "Другое")]
    return kb([[B(("• " + label) if key == active else label, f"h:{key}") for key, label in items]])


def menu_kb() -> InlineKeyboardMarkup:
    return kb([
        [B("Старт (.go)", "m:go")],
        [B("Роли сейчас", "m:roles"), B("Кто не скинул", "m:missing")],
        [B("Очистить роли", "m:clear"), B("Настройки", "m:settings")],
    ])


def restart_kb() -> InlineKeyboardMarkup:
    return kb([[B("Начать заново", "g:restart"), B("Отмена", "g:no")]])


def settings_kb(st: dict[str, Any]) -> InlineKeyboardMarkup:
    s = st["settings"]
    rows: list[list[InlineKeyboardButton]] = [
        [B("Игроки", "s:noop"), B("-", "s:max:-1"), B(str(s["max_players"]), "s:noop"),
         B("+", "s:max:+1")],
        [B(str(n), f"s:max:{n}") for n in (6, 8, 10, 12, 15, 20)],
        [B("Изменить приписку", "s:tag"), B("Сбросить", "s:tagreset")],
    ]
    for key, label in TOGGLES:
        rows.append([B(f"{'Вкл' if s[key] else 'Выкл'}: {label}", f"s:t:{key}")])
    rows.append([B("Закрыть", "s:close")])
    return kb(rows)
