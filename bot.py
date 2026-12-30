"""Send a single test message to one Telegram chat."""
import os

import requests


def main():
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    chat_id = os.environ["TELEGRAM_CHAT_ID"].strip()
    message = os.getenv("TELEGRAM_MESSAGE", "Hello from the CSE Price Tracker.")
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=(5, 20),
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise SystemExit(f"Telegram request failed: {type(exc).__name__}") from None
    if not result.get("ok"):
        raise RuntimeError("Telegram API did not accept the message")
    print("Telegram message sent.")


if __name__ == "__main__":
    main()
