import requests

TOKEN = "9120951385:AAE8wNuRrS1Eur69k7z_22uYHvYjPErCZ44"
CHAT_ID = "367162598"
MESSAGE = "Hello! මගේ CSE Price Tracker එක වැඩ!"

url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
payload = {
    "chat_id": CHAT_ID,
    "text": MESSAGE
}

response = requests.post(url, json=payload)
print(response.json())


