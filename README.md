# Stock Alert Monitor

FastAPI service plus a background worker that polls stock quotes, evaluates per-symbol threshold rules, and sends **Telegram** notifications when price is at or below your target. Rules, cooldowns, and alert history live in **PostgreSQL** so the API and worker can restart safely.

**Repository:** `stock_alert_monitor_jea` (portfolio / GitHub).

## Features

- REST API for alert rules (create, list, update, delete) and alert history
- Pluggable **price provider** (default: **Stooq**, no API key)
- Per-rule **cooldown** to limit repeat Telegram messages
- Optional **max quote age** to skip stale prices
- US **market session** modes (always on, regular hours, pre-market, after-hours)
- Worker **heartbeat** and `/api/v1/worker/status` for operational visibility
- **Telegram** send retries with timeout and backoff
- **Decimal** end-to-end for prices and thresholds (JSON thresholds as strings or ints, not floats)

## Tech stack

- **Python 3.12**, **FastAPI**, **Uvicorn**
- **SQLAlchemy 2**, **Alembic**, **PostgreSQL** (production); tests use in-memory SQLite
- **Pydantic Settings**, **httpx**, **python-dotenv**

## Setup (local)

1. Clone and enter the repo (example):

   ```powershell
   git clone https://github.com/YOUR_USERNAME/stock_alert_monitor_jea.git
   cd stock_alert_monitor_jea
   ```

2. Create a virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Copy environment template and edit **`.env`** (never commit it):

   ```powershell
   copy .env.example .env
   ```

   Set at least `DATABASE_URL`, and for real Telegram alerts `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

4. Run migrations (uses `DATABASE_URL` from `.env` or the environment):

   ```powershell
   alembic upgrade head
   ```

## Environment variables

Defined in **`.env.example`**. Application code reads them via `app.config.Settings` (env names are uppercase with underscores).

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL URL; `postgres://` is normalized to `postgresql://` |
| `TELEGRAM_BOT_TOKEN` | For Telegram | Bot token from [@BotFather](https://t.me/BotFather) |
| `TELEGRAM_CHAT_ID` | For Telegram | Destination chat ID |
| `MONITOR_INTERVAL_SECONDS` | No (default `60`) | Worker poll interval |
| `MARKET_SESSION_MODE` | No | `always_on`, `regular_only`, `include_premarket`, `include_afterhours` |
| `WORKER_STALE_SECONDS` | No | Heartbeat stale threshold; default `2 × MONITOR_INTERVAL_SECONDS` |
| `LOG_LEVEL` | No | e.g. `INFO`, `DEBUG` |
| `PRICE_PROVIDER` | No | `stooq` or `mock` |
| `PRICE_HTTP_TIMEOUT_SECONDS` | No | Quote HTTP timeout |
| `MAX_QUOTE_AGE_SECONDS` | No | `0` = disabled |
| `TELEGRAM_HTTP_TIMEOUT_SECONDS` | No | Telegram HTTP timeout |
| `TELEGRAM_MAX_RETRIES` | No | Send attempts |
| `TELEGRAM_RETRY_BACKOFF_SECONDS` | No | Backoff between retries |

## Run locally (Windows)

**Terminal 1 — API**

```powershell
cd path\to\stock_alert_monitor_jea
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

**Terminal 2 — worker**

```powershell
cd path\to\stock_alert_monitor_jea
.\.venv\Scripts\Activate.ps1
python -m app.worker.monitor
```

## API overview (v1)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness and DB check |
| GET | `/api/v1/worker/status` | Heartbeat and market mode |
| POST / GET / GET / PATCH / DELETE | `/api/v1/rules` … | Manage rules |
| GET | `/api/v1/alerts/history` | Alert history |
| POST | `/api/v1/alerts/test` | Test Telegram (optional custom `message`) |

Threshold alerts fire when **current price ≤ threshold**. Send `threshold_price` as a JSON **string** or **integer**, not a float.

## Deploy (Render)

`render.yaml` defines a Postgres database, a **Web** service (API), and a **Worker**. Connect the repo in Render, apply the blueprint, then set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in the dashboard for services that send alerts.

## Tests

```powershell
pytest
```

## Project layout

```
app/
  main.py              # FastAPI app
  config.py            # Settings (.env / env)
  db.py, models.py, schemas.py
  api/                 # Routers
  services/            # Prices, quotes, Telegram, alert engine, heartbeat, etc.
  worker/monitor.py    # Polling loop
alembic/               # Migrations
tests/
```

## License

MIT
