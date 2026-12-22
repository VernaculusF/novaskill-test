#!/usr/bin/env python3
"""Telegram-бот «база email»: принимает адрес, пишет его в Google Таблицу.

Запуск:
    export BOT_TOKEN="123456:AA..."
    export SHEET_WEBHOOK="https://script.google.com/macros/s/.../exec"
    python3 bot.py

Без SHEET_WEBHOOK бот работает в локальном режиме и складывает адреса в emails.csv.
Зависимостей нет — только стандартная библиотека.
"""

import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
SHEET_WEBHOOK = os.environ.get("SHEET_WEBHOOK", "").strip()
API = "https://api.telegram.org/bot{token}/{method}"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emails.csv")

HELP_TEXT = (
    "Пришлите email — я добавлю его в базу.\n"
    "Например: test@example.com"
)


def api(method, payload=None, timeout=40):
    url = API.format(token=BOT_TOKEN, method=method)
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(chat_id, text, reply_to=None):
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_to:
        payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    try:
        api("sendMessage", payload)
    except Exception as exc:  # сеть, лимиты — не роняем поллинг
        print("sendMessage failed:", exc, file=sys.stderr)


def row_for(message, email):
    user = message.get("from") or {}
    return {
        "email": email,
        "received_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "telegram_id": str(user.get("id", "")),
        "username": user.get("username", "") or "",
        "name": " ".join(
            part for part in [user.get("first_name", ""), user.get("last_name", "")] if part
        ),
        "chat_id": str((message.get("chat") or {}).get("id", "")),
    }


def to_sheets(row):
    payload = json.dumps(row, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        SHEET_WEBHOOK,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        body = resp.read().decode("utf-8", "replace")
    try:
        parsed = json.loads(body)
    except ValueError:
        parsed = {"ok": True, "raw": body[:200]}
    if not parsed.get("ok", True):
        raise RuntimeError(parsed.get("error") or "webhook rejected the row")
    return parsed


def to_csv(row):
    new_file = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    return {"ok": True, "target": "csv"}


def handle(message):
    chat_id = (message.get("chat") or {}).get("id")
    text = (message.get("text") or "").strip()
    if not chat_id:
        return

    if not text:
        send(chat_id, "Нужен текстовый адрес. Пришлите email сообщением.")
        return

    if text.startswith("/start"):
        send(chat_id, "Привет! " + HELP_TEXT)
        return
    if text.startswith("/help"):
        send(chat_id, HELP_TEXT)
        return

    email = text.split()[0].strip("<>()[]{},;").lower()
    if not EMAIL_RE.match(email):
        send(chat_id, "Это не похоже на email. Пример: test@example.com", message.get("message_id"))
        return

    row = row_for(message, email)
    try:
        result = to_sheets(row) if SHEET_WEBHOOK else to_csv(row)
    except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, OSError) as exc:
        print("write failed:", exc, file=sys.stderr)
        send(chat_id, "Не смог записать адрес, попробуйте ещё раз через минуту.", message.get("message_id"))
        return

    tail = "в таблицу" if result.get("target") != "csv" else "в локальный файл"
    send(chat_id, "Записал: {email}\nКуда: {tail}.".format(email=email, tail=tail), message.get("message_id"))


def selftest():
    """Проверка записи без Telegram: python3 bot.py --selftest"""
    message = {
        "chat": {"id": 0},
        "from": {"id": 1, "username": "selftest", "first_name": "Тест", "last_name": "Проверка"},
        "text": "selftest@example.com",
        "message_id": 1,
    }
    row = row_for(message, "selftest@example.com")
    print("Строка, которая уйдёт в таблицу:")
    print(json.dumps(row, ensure_ascii=False, indent=2))
    try:
        result = to_sheets(row) if SHEET_WEBHOOK else to_csv(row)
    except Exception as exc:
        print("Ошибка записи:", exc, file=sys.stderr)
        return 1
    print("Результат:", json.dumps(result, ensure_ascii=False))
    print("Цель:", "Google Таблица" if SHEET_WEBHOOK else "локальный emails.csv")
    return 0


def main():
    if not BOT_TOKEN:
        sys.exit("Задайте BOT_TOKEN: export BOT_TOKEN=\"токен из @BotFather\"")

    me = api("getMe")
    username = me["result"].get("username", "")
    print("Бот запущен: @{}".format(username))
    print("Режим записи: {}".format("Google Таблица" if SHEET_WEBHOOK else "локальный emails.csv"))

    offset = None
    while True:
        try:
            payload = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            updates = api("getUpdates", payload, timeout=45).get("result", [])
        except Exception as exc:
            print("getUpdates failed:", exc, file=sys.stderr)
            time.sleep(3)
            continue

        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message")
            if message:
                handle(message)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    try:
        main()
    except KeyboardInterrupt:
        print("\nОстановлен.")
