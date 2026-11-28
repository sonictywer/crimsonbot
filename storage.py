from __future__ import annotations

import copy
import json
import logging
import os
import sqlite3
from typing import Any

log = logging.getLogger("rolesbot")

DEFAULT_TAG = "𝐶𝑟𝑖𝑚𝑠𝑜𝑛 ⋆ {ник} 🩸"

DEFAULT_SETTINGS: dict[str, Any] = {
    "max_players": 10,
    "timeout": 60,
    "tag": DEFAULT_TAG,
    "auto_start": True,
    "auto_clear": True,
    "auto_pin": True,
    "auto_go_full": True,
    "mention": True,
    "repeat": False,
}


def default_state() -> dict[str, Any]:
    return {
        "settings": copy.deepcopy(DEFAULT_SETTINGS),
        "players": [],
        "roles": {},
        "nicks": {},
        "phase": "idle",
        "reg_open": False,
        "reg_msg_id": None,
        "status_msg_id": None,
        "list_msg_id": None,
        "go_started": 0.0,
        "pending": None,
        "sp_lists": {},
        "whitelist": {},
        "active_sp": None,
        "name_fmt": {},
        "custom_roles": {},
    }


class Store:
    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS chats (chat_id INTEGER PRIMARY KEY, data TEXT NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS app_config (key TEXT PRIMARY KEY, value TEXT)"
        )
        self._db.commit()
        self._cache: dict[int, dict[str, Any]] = {}

    def get(self, chat_id: int) -> dict[str, Any]:
        if chat_id in self._cache:
            return self._cache[chat_id]
        state = default_state()
        row = self._db.execute("SELECT data FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
        if row:
            try:
                saved = json.loads(row[0])
                if not isinstance(saved, dict):
                    raise ValueError("состояние чата не объект")
                settings = saved.pop("settings", {})
                state.update(saved)
                if isinstance(settings, dict):
                    state["settings"].update(settings)
            except (ValueError, TypeError):
                log.exception("Не удалось прочитать состояние чата %s, беру пустое", chat_id)
        self._cache[chat_id] = state
        return state

    def save(self, chat_id: int) -> None:
        state = self._cache.get(chat_id)
        if state is None:
            return
        try:
            self._db.execute(
                "INSERT INTO chats (chat_id, data) VALUES (?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET data = excluded.data",
                (chat_id, json.dumps(state, ensure_ascii=False)),
            )
            self._db.commit()
        except sqlite3.Error:
            log.exception("Не удалось сохранить состояние чата %s", chat_id)

    def chat_ids(self) -> list[int]:
        return [r[0] for r in self._db.execute("SELECT chat_id FROM chats").fetchall()]

    def get_log_chat(self) -> int | None:
        row = self._db.execute(
            "SELECT value FROM app_config WHERE key = 'log_chat_id'"
        ).fetchone()
        if not row or row[0] in (None, ""):
            return None
        try:
            return int(row[0])
        except (TypeError, ValueError):
            log.warning("В настройках найден некорректный ID лог-чата")
            return None

    def set_log_chat(self, chat_id: int | None) -> None:
        value = str(chat_id) if chat_id is not None else None
        self._db.execute(
            "INSERT INTO app_config (key, value) VALUES ('log_chat_id', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (value,),
        )
        self._db.commit()
