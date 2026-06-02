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

- **Top Gainers** / **Top Losers** — watchlist sorted by today's percent change.
- **Most Active** — watchlist sorted by today's volume.
- **Unusual Options Activity** — contracts on the nearest expiry where volume ≥ 500 and volume/open-interest ≥ 2.

Panels auto-refresh every 60s. Quote data is cached for 60s and options chains for 5min to avoid hammering Yahoo.

## Configuring the watchlist

Edit `watchlist.txt` (one ticker per line, `#` comments allowed), or use the in-app add/remove controls — they edit the same file.
