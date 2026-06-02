# Hot Stocks Dashboard

A live web dashboard for tracking hot stocks and unusual options activity, backed by Yahoo Finance via `yfinance`.

## Setup

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```
uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000>.

## What's shown

- **Watchlist Snapshot** — full OHLCV (open, high, low, close, %, volume) per ticker plus a 30-day close-price sparkline drawn from the local history store.
- **Top Gainers** / **Top Losers** — watchlist sorted by today's percent change.
- **Most Active** — watchlist sorted by today's volume.
- **Unusual Options Activity** — contracts on the nearest expiry where volume ≥ 500 and volume/open-interest ≥ 2.

Panels auto-refresh every 60s. Quote data is cached for 60s and options chains for 5min to avoid hammering Yahoo.

## Historical data

Every quote refresh upserts the last ~1 month of daily OHLCV bars into `history.db` (SQLite, single file at the project root). The DB accumulates across runs, so over time the sparkline and any future analytics have months of real history to work with even though yfinance only hands back a window at a time. Delete the file to start fresh.

## Configuring the watchlist

Edit `watchlist.txt` (one ticker per line, `#` comments allowed), or use the in-app add/remove controls — they edit the same file.
