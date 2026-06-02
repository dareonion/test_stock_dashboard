from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import storage
from .data import DB_PATH, HISTORY_DAYS, get_quotes, get_unusual_options, load_watchlist, save_watchlist

BASE = Path(__file__).resolve().parent
WATCHLIST_PATH = BASE.parent / "watchlist.txt"

app = FastAPI(title="Hot Stocks Dashboard")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


def sparkline(values: list[float]) -> str:
    if not values or len(values) < 2:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    lo, hi = min(values), max(values)
    if hi == lo:
        return blocks[0] * len(values)
    return "".join(blocks[min(7, int((v - lo) / (hi - lo) * 7))] for v in values)


def bar(value: int, max_value: int, width: int = 10) -> str:
    if max_value <= 0:
        return "░" * width
    filled = min(width, max(0, int(value / max_value * width)))
    return "█" * filled + "░" * (width - filled)


def fmt_num(n: object) -> str:
    if isinstance(n, (int, float)):
        return f"{n:,.0f}" if isinstance(n, float) else f"{n:,}"
    return str(n)


templates.env.filters["spark"] = sparkline
templates.env.filters["bar"] = bar
templates.env.filters["fmt_num"] = fmt_num


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html")


@app.get("/partials/movers", response_class=HTMLResponse)
def movers(request: Request, kind: str = "gainers") -> HTMLResponse:
    symbols = load_watchlist(WATCHLIST_PATH)
    quotes = get_quotes(symbols)
    if kind == "losers":
        quotes.sort(key=lambda q: q.change_pct)
        title = "Top Losers"
    elif kind == "volume":
        quotes.sort(key=lambda q: q.volume, reverse=True)
        title = "Most Active"
    else:
        kind = "gainers"
        quotes.sort(key=lambda q: q.change_pct, reverse=True)
        title = "Top Gainers"
    return templates.TemplateResponse(
        request,
        "partials/movers.html",
        {"quotes": quotes[:10], "title": title, "kind": kind},
    )


@app.get("/partials/options", response_class=HTMLResponse)
def options(request: Request) -> HTMLResponse:
    symbols = load_watchlist(WATCHLIST_PATH)
    opts = get_unusual_options(symbols)
    max_vol = max((o.volume for o in opts), default=1)
    return templates.TemplateResponse(
        request,
        "partials/options.html",
        {"options": opts[:15], "max_vol": max_vol},
    )


@app.get("/partials/snapshot", response_class=HTMLResponse)
def snapshot(request: Request) -> HTMLResponse:
    symbols = load_watchlist(WATCHLIST_PATH)
    quotes = get_quotes(symbols)
    quotes.sort(key=lambda q: q.symbol)
    return templates.TemplateResponse(
        request,
        "partials/snapshot.html",
        {
            "quotes": quotes,
            "bar_count": storage.row_count(DB_PATH),
            "history_days": HISTORY_DAYS,
        },
    )


@app.get("/partials/watchlist", response_class=HTMLResponse)
def watchlist(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/watchlist.html",
        {"symbols": load_watchlist(WATCHLIST_PATH)},
    )


@app.post("/watchlist/add")
def watchlist_add(symbol: str = Form(...)) -> Response:
    sym = symbol.strip().upper()
    if sym:
        current = load_watchlist(WATCHLIST_PATH)
        if sym not in current:
            current.append(sym)
            save_watchlist(WATCHLIST_PATH, current)
    return Response(status_code=204)


@app.post("/watchlist/remove")
def watchlist_remove(symbol: str = Form(...)) -> Response:
    sym = symbol.strip().upper()
    current = [s for s in load_watchlist(WATCHLIST_PATH) if s != sym]
    save_watchlist(WATCHLIST_PATH, current)
    return Response(status_code=204)
