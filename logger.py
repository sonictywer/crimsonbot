"""Локальное и Telegram-логирование бота."""
from __future__ import annotations

import asyncio
import logging
import re
import traceback
from html import escape
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable


_LEVEL_LABELS = {
    logging.DEBUG: "DEBUG",
    logging.INFO: "INFO",
    logging.WARNING: "WARNING",
    logging.ERROR: "ERROR",
    logging.CRITICAL: "CRITICAL",
}


class TelegramLogHandler(logging.Handler):
    """Отправляет записи логов в настроенную группу, не блокируя обработчики бота."""

    def __init__(
        self,
        bot,
        get_chat_id: Callable[[], int | None],
        *,
        level: int = logging.WARNING,
        queue_size: int = 300,
    ) -> None:
        super().__init__(level)
        self.bot = bot
        self.get_chat_id = get_chat_id
        self.queue: asyncio.Queue[logging.LogRecord | None] = asyncio.Queue(
            maxsize=queue_size
        )
        self.loop: asyncio.AbstractEventLoop | None = None
        self.worker: asyncio.Task | None = None
        self._closing = False
        self._dropped = 0
        self._token = None

    def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.worker = asyncio.create_task(
            self._deliver(), name="telegram-log-delivery"
        )

    def emit(self, record: logging.LogRecord) -> None:
        if self._closing or self.loop is None or self.loop.is_closed():
            return
        try:
            self.loop.call_soon_threadsafe(self._enqueue, record)
        except RuntimeError:
            self.handleError(record)

    def _enqueue(self, record: logging.LogRecord) -> None:
        try:
            self.queue.put_nowait(record)
        except asyncio.QueueFull:
            self._dropped += 1

    @staticmethod
    def _clean(value: str) -> str:
        """Убирает токен бота из сообщений и трассировок перед отправкой."""
        return re.sub(
            r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b",
            "<BOT_TOKEN скрыт>",
            value,
        )

    @staticmethod
    def _split(text: str, limit: int = 3500) -> list[str]:
        if not text:
            return []
        parts: list[str] = []
        while len(text) > limit:
            cut = text.rfind("\n", 0, limit)
            if cut < limit // 2:
                cut = limit
            parts.append(text[:cut])
            text = text[cut:].lstrip("\n")
        if text:
            parts.append(text)
        return parts

    async def _deliver(self) -> None:
        while True:
            record = await self.queue.get()
            try:
                if record is None:
                    return
                chat_id = self.get_chat_id()
                if chat_id is not None:
                    await self._send_record(chat_id, record)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Сбой доставки не должен влиять на работу основного бота.
                # Подробности остаются в локальном файле, без рекурсивной отправки.
                pass
            finally:
                self.queue.task_done()

    async def _send_record(self, chat_id: int, record: logging.LogRecord) -> None:
        stamp = datetime.fromtimestamp(record.created).astimezone().strftime(
            "%d.%m.%Y · %H:%M:%S"
        )
        level = _LEVEL_LABELS.get(record.levelno, record.levelname.upper())
        message = self._clean(record.getMessage())
        location = f"{record.pathname}:{record.lineno}"
        badge = {
            "WARNING": "⚠️ ПРЕДУПРЕЖДЕНИЕ",
            "ERROR": "🔴 ОШИБКА",
            "CRITICAL": "🚨 КРИТИЧЕСКАЯ ОШИБКА",
        }.get(level, level)
        header = (
            f"{badge}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"<b>Время:</b> <code>{escape(stamp)}</code>\n"
            f"<b>Модуль:</b> <code>{escape(record.name)}</code>\n"
            f"<b>Файл:</b> <code>{escape(location)}</code>\n"
            f"<b>Функция:</b> <code>{escape(record.funcName)}</code>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"<b>Что произошло</b>\n<pre>{escape(message[:2200])}</pre>"
        )
        await self.bot.send_message(
            chat_id,
            header,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )

        trace = ""
        if record.exc_info:
            trace = "".join(traceback.format_exception(*record.exc_info))
        elif record.stack_info:
            trace = record.stack_info
        if trace:
            trace = self._clean(trace)
            chunks = self._split(trace, limit=3000)
            for index, chunk in enumerate(chunks, start=1):
                body = (
                    f"🧩 <b>Трассировка · часть {index}/{len(chunks)}</b>\n"
                    f"<pre>{escape(chunk)}</pre>"
                )
                await self.bot.send_message(
                    chat_id,
                    body[:3900],
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )

    async def close(self) -> None:
        self._closing = True
        if self.worker is None or self.worker.done():
            return
        try:
            await asyncio.wait_for(self.queue.join(), timeout=3)
            await self.queue.put(None)
            await asyncio.wait_for(self.worker, timeout=3)
        except asyncio.TimeoutError:
            self.worker.cancel()
            try:
                await self.worker
            except asyncio.CancelledError:
                pass
        finally:
            self.worker = None


def configure_logging(base_dir: Path) -> logging.Logger:
    """Настраивает единый вывод в консоль и файл с ротацией."""
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%d.%m.%Y %H:%M:%S",
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        log_dir / "bot.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root.addHandler(console)
    root.addHandler(file_handler)
    return logging.getLogger("rolesbot")
