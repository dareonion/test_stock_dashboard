# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

- Install: `pip install -r requirements.txt` (use a venv: `python3 -m venv .venv && source .venv/bin/activate`)
- Run dev server: `uvicorn app.main:app --reload` (serves on http://127.0.0.1:8000)
- No tests, no linter, no formatter are configured.

## Architecture

A FastAPI server renders Jinja2 templates and HTMX-driven partials for a single-page dashboard. There is **no JS framework** — interactivity is plain HTMX attributes on HTML.

### Module layout

- `app/main.py` — FastAPI routes. `/` renders the shell; `/partials/*` return HTML fragments that HTMX swaps into the shell. Watchlist mutations (`/watchlist/add`, `/watchlist/remove`) return `204 No Content` and the client broadcasts a `watchlist-changed` event on `body` so dependent panels refetch.
- `app/data.py` — All Yahoo Finance access via `yfinance`. Two domain dataclasses: `Quote` (full OHLCV + persisted history) and `UnusualOption` (contract + vol/OI). A tiny TTL dict cache (`_cache`, guarded by `_lock`) sits in front of every fetch — `QUOTE_TTL=60s`, `OPTIONS_TTL=300s` — to avoid yfinance rate-limit pressure. The cache is per-process and in-memory; restarting clears it. Every quote fetch upserts the returned daily bars into the SQLite history store.
- `app/storage.py` — SQLite persistence for daily OHLCV bars. Single table `daily_bars(symbol, date, open, high, low, close, volume)` keyed by `(symbol, date)`. `INSERT OR REPLACE` semantics mean the same bar can be re-fetched cheaply without dupes. The DB file is `history.db` at the project root (gitignored). `recent_closes()` powers the sparkline.
- `app/templates/index.html` — Page shell with HTMX polling triggers (`hx-trigger="load, every 60s, watchlist-changed from:body"`). Each panel is a `<section>` that loads its own partial.
- `app/templates/partials/*.html` — Self-contained fragments (each ships its own `<h2>` and table). Partials are not composed.
- `app/static/styles.css` — Dark theme using CSS variables for colors.
- `watchlist.txt` — Newline-delimited tickers at the repo root. Single source of truth for which symbols get scanned. Edited via the UI (`save_watchlist` rewrites the whole file) or by hand.
- `history.db` — SQLite OHLCV store, generated and grown by `app/data.py`. Gitignored.

### Data flow & what "hot" means

Panels like *Top Gainers* don't query market-wide screens — yfinance doesn't expose them reliably. Instead, every panel:

1. Loads the watchlist from `watchlist.txt`,
2. Calls `get_quotes(symbols)` (single batched `yf.download(period="1mo", ...)` for all tickers),
3. Each call upserts ~22 daily bars per symbol into `history.db`, then attaches the last `HISTORY_DAYS` (30) closes from the DB onto each `Quote.history` for the sparkline,
4. Sorts the resulting `Quote` list by the relevant key (`change_pct`, `volume`),
5. Slices the top N.

"Hot" is therefore **relative to the configured watchlist**, not the market. If you want broader coverage, expand `watchlist.txt`.

The sparkline window is driven by `HISTORY_DAYS` in `app/data.py`. Sparklines extend beyond the 1-month yfinance window over time as the DB accumulates — the in-memory fetch is bounded, the persisted store is not.

Unusual options are scanned only on the **nearest expiry** per symbol. The thresholds (`min_volume=500`, `min_ratio=2.0`, `max_per_symbol=2`) are arguments to `get_unusual_options()` in `app/data.py` — tune there.

### Display helpers

`sparkline()` and `bar()` in `main.py` are registered as Jinja filters (`|spark`, `|bar(max)`) along with `|fmt_num`. They render Unicode block-character mini-charts in templates — no SVG/canvas dependency.

## Conventions

- **New panel?** Add a `/partials/<name>` route in `main.py` returning a template, then add `<section hx-get="/partials/<name>" hx-trigger="load, every 60s, watchlist-changed from:body" hx-swap="innerHTML"></section>` to `index.html`. No JS wiring needed. Use `class="wide"` on the section to make it span the full grid row.
- **New data source?** Add a `_fetch_*` function in `data.py` and gate it behind `_cached(key, ttl, lambda: ...)`. Bypassing the cache makes yfinance rate-limit during development.
- **Per-symbol failures are swallowed** in `_fetch_quotes` and `_fetch_unusual_options` so one bad ticker (network blip, delisted) doesn't break the whole panel. Keep this behavior when adding new fetchers.
- **Starlette `TemplateResponse` uses the new signature**: `templates.TemplateResponse(request, "name.html", {...})`. The legacy `("name.html", {"request": request, ...})` form raises on the Starlette version pinned here.
