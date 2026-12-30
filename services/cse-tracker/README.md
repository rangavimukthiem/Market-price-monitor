# EKAFY CSE web portal

Lightweight FastAPI/Jinja2/HTMX server-side portal. It reads stored quotes from `price_snapshots`; it does not call the CSE API or run a worker. It connects only to `cse_bot` and Redis database 2.

## Existing schema assumptions

The worker/bot schema was not present in this workspace. The app expects:

* `users(telegram_id, active, tier)`
* `watchlist(id, user_telegram_id, symbol, avg_price, qty, target_pct, stop_pct, last_alert_state)` and a unique key on `(user_telegram_id, symbol)` for imports
* `price_snapshots(symbol, last_price, pct_change, volume, updated_at)`
* `alert_queue(id, status, created_at)`

Align these names in `app/web/routes_user.py` and `routes_admin.py` if the worker uses different columns. Existing alert queue status values should include `pending`, `failed`, and `sent`.

## Deploy on ekserver

1. Copy `.env.example` to `.env`. Set a long random `SESSION_SECRET`, the cse_bot database credentials, and the Traefik certificate resolver used by the platform. Keep `.env` private.
2. Apply `sql/002_web_auth.sql` to **cse_bot only**. Ensure the expected `users` table exists and has `telegram_id`, `active`, and `tier` first.
3. Ensure `watchlist` has a unique index over `(user_telegram_id, symbol)` so imports upsert safely.
4. Set `WEB_HOST=mycse.ekafy.com` in `.env`, then from this directory run `docker compose up -d --build ekafy-cse-web` after the external `ekafy-net`, MariaDB, Redis, and Traefik services are running.
5. Create/promote an admin interactively: `docker compose exec ekafy-cse-web python -m app.web.create_admin TELEGRAM_ID --email admin@example.com`.

The website is `ekafy-cse-web`, which runs Uvicorn on port 8000. Route `mycse.ekafy.com` to this container in Traefik/ServerPanel, and remove the old route to the notifier container so the hostname has one web backend. The root `main.py` is a one-shot announcement sender; it is not a web server or a continuously running bot. It is available only as a manual Compose profile:

```bash
docker compose --profile announcer run --rm ekafy-cse-announcer
```

Do not configure the announcer with an automatic restart policy: each successful run sends the announcement and exits. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_IDS` in the private `.env` before running it. The token previously hard-coded in the root scripts was exposed; revoke it with BotFather and use a replacement.

The SQL migration adds nullable email/password login fields; existing Telegram users remain valid and can be promoted to administrators. Passwords require at least 12 characters and are bcrypt hashed. Every state-changing form includes a session-bound CSRF token. Sessions use signed, HttpOnly, SameSite=Lax cookies and secure cookies by default.

## Configuration

Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `REDIS_URL`, `SESSION_SECRET`, `COOKIE_SECURE`, `WEB_HOST`, and `TRAEFIK_CERTRESOLVER` in `.env`. The compose service pins database name to `cse_bot` and Redis to DB 2. For the manual announcer, also set `TELEGRAM_BOT_TOKEN` and comma-separated `TELEGRAM_CHAT_IDS`.
