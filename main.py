import os
import time
import requests

TOKEN = "9120951385:AAE8wNuRrS1Eur69k7z_22uYHvYjPErCZ44"
URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

MESSAGE = """📢 Announcement:
Your CSE Portfolio Watcher is now live! 🚀"""

# Replace with IDs from your database (e.g. MariaDB table of users who /start-ed the bot)
CHAT_IDS = [
    "367162598",
    "6229727363"
]
# "123456789",6229727367


def send_announcement(chat_ids, text, parse_mode=None):
    results = {"sent": 0, "blocked": 0, "failed": 0}

    for chat_id in chat_ids:
        payload = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode

        while True:
            resp = requests.post(URL, json=payload, timeout=15)
            data = resp.json()

            if resp.status_code == 200 and data.get("ok"):
                results["sent"] += 1
                break

            error_code = data.get("error_code")
            if error_code == 429:
                retry_after = data.get("parameters", {}).get("retry_after", 5)
                time.sleep(retry_after + 0.5)
                continue
            elif error_code == 403:
                # User blocked the bot or deactivated their account
                results["blocked"] += 1
                print(f"Blocked/unreachable: {chat_id}")
                break
            else:
                results["failed"] += 1
                print(f"Failed for {chat_id}: {data}")
                break

        # Stay safely under Telegram's broadcast rate limits
        time.sleep(0.05)

    return results

if __name__ == "__main__":
    summary = send_announcement(CHAT_IDS, MESSAGE)
    # print("Done:", summary)