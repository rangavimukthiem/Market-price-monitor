# EKAFY CSE web portal

Lightweight FastAPI/Jinja2/HTMX server-side portal. It reads stored quotes from `price_snapshots`; it does not call the CSE API or run a worker. It connects only to `cse_bot` and Redis database 2.

## Existing schema assumptions

The worker/bot schema was not present in this workspace. The app expects:

* `users(telegram_id UNIQUE, active, tier)`
* `watchlist(id, user_telegram_id, symbol, avg_price, qty, target_pct, stop_pct, last_alert_state)` and a unique key on `(user_telegram_id, symbol)` for imports
* `price_snapshots(symbol, last_price, pct_change, volume, updated_at)`
* `alert_queue(id, status, created_at)`

Align these names in `app/web/routes_user.py` and `routes_admin.py` if the worker uses different columns. Existing alert queue status values should include `pending`, `failed`, and `sent`.

## Deploy on ekserver

1. Copy `.env.example` to `.env`. Set a long random `SESSION_SECRET`, the cse_bot database credentials, and the Traefik certificate resolver used by the platform. Keep `.env` private.
2. Apply `sql/002_web_auth.sql` to **cse_bot only**. Ensure the expected `users` table exists and has `telegram_id`, `active`, and `tier` first.
3. Ensure `watchlist` has a unique index over `(user_telegram_id, symbol)` so imports upsert safely.
4. Set `WEB_HOST=mycse.ekafy.com` in `.env`, then from this directory run `docker compose up -d --build ekafy-cse-web` after the external `ekafy-net`, MariaDB, Redis, and Traefik services are running.
5. Start Telegram `/start` registration: `docker compose --profile bot up -d --build ekafy-cse-bot`.
6. Create/promote an admin interactively: `docker compose exec ekafy-cse-web python -m app.web.create_admin TELEGRAM_ID --email admin@example.com`.

The website is `ekafy-cse-web`, which runs Uvicorn on port 8000. Route `mycse.ekafy.com` to this container in Traefik/ServerPanel, and remove the old route to the notifier container so the hostname has one web backend.

The runtime account in `.env` must be allowed to use `cse_bot`. Do not use a tenant-only account such as `ekafy_admin` unless it has an explicit grant for `cse_bot`. A MariaDB administrator can provision a dedicated account (replace the password before running):

```sql
CREATE USER IF NOT EXISTS 'cse_web'@'%' IDENTIFIED BY 'REPLACE_WITH_A_LONG_RANDOM_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE ON cse_bot.* TO 'cse_web'@'%';
```

Set `DB_USER=cse_web` and the same chosen password in `.env`, then recreate the web and bot containers. These grants are limited to `cse_bot`; they do not grant access to `ekafy_master` or any `db_tenant_*` database. Apply the SQL migration separately with a MariaDB account that has the required DDL privileges.

The `ekafy-cse-bot` service runs the long-polling `/start` registration handler. It stores each private Telegram user's ID in `cse_bot.users` with `active=1` and `tier='free'`; repeat `/start` updates do not create duplicate rows or reactivate an admin-disabled account. The migration adds a unique index on `users.telegram_id`, which the upsert requires. Ensure existing rows have no duplicate Telegram IDs before applying it. Only one process can poll updates for this token; do not start this profile if another service already polls the same bot or owns its webhook.

The root `main.py` is a one-shot announcement sender; it is not a web server or a continuously running bot. By default it selects active recipients from `cse_bot.users`. An explicit `TELEGRAM_CHAT_IDS` list can override that selection. It is available only as a manual Compose profile:

```bash
docker compose --profile announcer run --rm ekafy-cse-announcer
```

Do not configure the announcer with an automatic restart policy: each successful run sends the announcement and exits. Set `TELEGRAM_BOT_TOKEN` in the private `.env`; leave `TELEGRAM_CHAT_IDS` empty to use active database users. The token previously hard-coded in the root scripts was exposed; revoke it with BotFather and use a replacement.

The SQL migration adds nullable email/password login fields; existing Telegram users remain valid and can be promoted to administrators. Passwords require at least 12 characters and use bcrypt (with scrypt fallback where the bcrypt wheel is unavailable). Every state-changing form includes a session-bound CSRF token. Sessions use signed, HttpOnly, SameSite=Lax cookies and secure cookies by default.

## Configuration

Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `REDIS_URL`, `SESSION_SECRET`, `COOKIE_SECURE`, `WEB_HOST`, `TRAEFIK_CERTRESOLVER`, and `TELEGRAM_BOT_TOKEN` in `.env`. The compose service pins database name to `cse_bot` and Redis to DB 2. For the manual announcer, `TELEGRAM_CHAT_IDS` is optional and comma-separated.
