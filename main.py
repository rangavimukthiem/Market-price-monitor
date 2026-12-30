"""Send one Telegram announcement, then exit. Configure credentials with environment variables."""
import os
import sys
import time

import requests
import mysql.connector


MESSAGE = os.getenv(
    "TELEGRAM_MESSAGE",
    "Announcement: Your CSE Portfolio Watcher is now live!",
)


def registered_chat_ids():
    """Optional explicit override; otherwise announce to active registered users."""
    override = [value.strip() for value in os.getenv("TELEGRAM_CHAT_IDS", "").split(",") if value.strip()]
    if override:
        return override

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
        cursor.execute("SELECT telegram_id FROM users WHERE active=1 ORDER BY telegram_id")
        chat_ids = [str(row[0]) for row in cursor.fetchall()]
    finally:
        cursor.close()
        connection.close()
    if not chat_ids:
        raise ValueError("No active registered Telegram users found in cse_bot.users")
    return chat_ids


def send_announcement(chat_ids, text, token, parse_mode=None):
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is required")
    if not chat_ids:
        raise ValueError("No Telegram recipients were found")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    results = {"sent": 0, "blocked": 0, "failed": 0}

    for chat_id in chat_ids:
        payload = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode

        for attempt in range(5):
            try:
                response = requests.post(url, json=payload, timeout=(5, 20))
                data = response.json()
            except (requests.RequestException, ValueError) as exc:
                results["failed"] += 1
                # Requests exception messages can contain the full bot API URL.
                print(f"Request failed for chat {chat_id}: {type(exc).__name__}", file=sys.stderr)
                break

            if response.ok and data.get("ok"):
                results["sent"] += 1
                break

            error_code = data.get("error_code", response.status_code)
            if error_code == 429 and attempt < 4:
                retry_after = data.get("parameters", {}).get("retry_after", 5)
                time.sleep(min(float(retry_after), 300) + 0.5)
                continue
            if error_code == 403:
                results["blocked"] += 1
                print(f"Blocked or unreachable chat: {chat_id}", file=sys.stderr)
            else:
                results["failed"] += 1
                print(f"Telegram request failed for chat {chat_id}: HTTP {response.status_code}, error {error_code}", file=sys.stderr)
            break

        time.sleep(0.05)

    return results


if __name__ == "__main__":
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_ids = registered_chat_ids()
    summary = send_announcement(chat_ids, MESSAGE, token)
    print("Done:", summary)
    if summary["failed"]:
        raise SystemExit(1)
