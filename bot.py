"""Minimal Telegram /start poller that records private chat IDs in cse_bot.users."""
import os
import time

import mysql.connector
import requests


TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API_URL = f"https://api.telegram.org/bot{TOKEN}/"


class TelegramApiError(RuntimeError):
    pass


def telegram_call(method, payload, timeout=(5, 40)):
    try:
        response = requests.post(API_URL + method, json=payload, timeout=timeout)
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        # Never log the exception text; it may contain the token-bearing API URL.
        raise TelegramApiError(type(exc).__name__) from None
    if not response.ok or not body.get("ok"):
        raise TelegramApiError(f"HTTP {response.status_code}; Telegram error {body.get('error_code', 'unknown')}")
    return body.get("result")


def save_registered_user(telegram_id):
    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST", "ekafy-mariadb"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "cse_bot"),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connection_timeout=5,
    )
    cursor = connection.cursor()
    try:
        cursor.execute(
            """INSERT INTO users (telegram_id, active, tier)
               VALUES (%s, 1, 'free')
               ON DUPLICATE KEY UPDATE telegram_id=VALUES(telegram_id)""",
            (telegram_id,),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def handle_update(update):
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat = message.get("chat") or {}
    text = (message.get("text") or "").strip()
    command = text.split(maxsplit=1)[0].split("@", 1)[0] if text else ""
    if chat.get("type") != "private" or command != "/start":
        return

    sender = message.get("from") or {}
    telegram_id = sender.get("id")
    chat_id = chat.get("id")
    if telegram_id is None or chat_id is None or int(telegram_id) != int(chat_id):
        return

    save_registered_user(int(telegram_id))
    try:
        telegram_call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": "You are registered for public CSE price alerts. This is not financial advice.",
            },
            timeout=(5, 20),
        )
    except TelegramApiError as exc:
        print(f"Registration saved; welcome message failed ({exc}).")
    else:
        print(f"Registered Telegram user {telegram_id}.")


def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in the private environment file.")
    if not os.getenv("DB_USER") or not os.getenv("DB_PASSWORD"):
        raise SystemExit("Set DB_USER and DB_PASSWORD for cse_bot.")

    offset = None
    backoff = 2
    print("Telegram registration poller started.")
    while True:
        payload = {"timeout": 30}
        if offset is not None:
            payload["offset"] = offset
        try:
            updates = telegram_call("getUpdates", payload)
            backoff = 2
        except TelegramApiError as exc:
            print(f"Telegram polling failed ({exc}); retrying in {backoff}s.")
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue

        for update in updates or []:
            update_id = update.get("update_id")
            try:
                handle_update(update)
            except Exception as exc:
                print(f"Could not save registration ({type(exc).__name__}); update will be retried.")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                break
            if update_id is not None:
                offset = int(update_id) + 1
            backoff = 2


if __name__ == "__main__":
    main()
