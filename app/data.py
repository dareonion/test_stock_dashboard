from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Callable

import yfinance as yf

from . import storage

DB_PATH = Path(__file__).resolve().parent.parent / "history.db"
HISTORY_DAYS = 30


@dataclass
class Quote:
    symbol: str
    open: float
    high: float
    low: float
    close: float
    prev_close: float
    volume: int
    history: list[float] = field(default_factory=list)

    @property
    def price(self) -> float:
        return self.close

    @property
    def change_pct(self) -> float:
        if self.prev_close == 0:
            return 0.0
        return (self.close - self.prev_close) / self.prev_close * 100


@dataclass
class UnusualOption:
    contract: str
    type: str  # "C" or "P"
    volume: int
    open_interest: int

    @property
    def vol_oi_ratio(self) -> float:
        if self.open_interest == 0:
            return 0.0
        return self.volume / self.open_interest


_cache: dict[str, tuple[float, object]] = {}
_lock = Lock()
QUOTE_TTL = 60
OPTIONS_TTL = 300


def _cached(key: str, ttl: float, fn: Callable[[], object]) -> object:
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (time.time(), val)
    return val


def load_watchlist(path: Path) -> list[str]:
    if not path.exists():
        return []
    out: list[str] = []
    for line in path.read_text().splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(s.upper())
    return out


def save_watchlist(path: Path, symbols: list[str]) -> None:
    path.write_text("\n".join(symbols) + ("\n" if symbols else ""))


def get_quotes(symbols: list[str]) -> list[Quote]:
    if not symbols:
        return []
    key = "quotes:" + ",".join(sorted(symbols))
    return _cached(key, QUOTE_TTL, lambda: _fetch_quotes(symbols))  # type: ignore[return-value]


def _fetch_quotes(symbols: list[str]) -> list[Quote]:
    try:
        data = yf.download(
            tickers=symbols,
            period="1mo",
            interval="1d",
            group_by="ticker",
            progress=False,
            auto_adjust=False,
            threads=True,
        )
    except Exception:
        return []

    storage.init_db(DB_PATH)
    bar_rows: list[tuple] = []
    quotes: list[Quote] = []

    for sym in symbols:
        try:
            df = data[sym] if len(symbols) > 1 else data
            df = df.dropna()
            if df.empty:
                continue
            for ts, row in df.iterrows():
                bar_rows.append(
                    (
                        sym,
                        ts.strftime("%Y-%m-%d"),
                        float(row["Open"]),
                        float(row["High"]),
                        float(row["Low"]),
                        float(row["Close"]),
                        int(row["Volume"]),
                    )
                )
            last = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else last
            quotes.append(
                Quote(
                    symbol=sym,
                    open=float(last["Open"]),
                    high=float(last["High"]),
                    low=float(last["Low"]),
                    close=float(last["Close"]),
                    prev_close=float(prev["Close"]),
                    volume=int(last["Volume"]),
                )
            )
        except Exception:
            continue

    storage.upsert_bars(DB_PATH, bar_rows)

    for q in quotes:
        q.history = storage.recent_closes(DB_PATH, q.symbol, HISTORY_DAYS)

    return quotes


def get_unusual_options(
    symbols: list[str],
    min_volume: int = 500,
    min_ratio: float = 2.0,
    max_per_symbol: int = 2,
) -> list[UnusualOption]:
    if not symbols:
        return []
    key = f"opts:{','.join(sorted(symbols))}:{min_volume}:{min_ratio}:{max_per_symbol}"
    return _cached(  # type: ignore[return-value]
        key,
        OPTIONS_TTL,
        lambda: _fetch_unusual_options(symbols, min_volume, min_ratio, max_per_symbol),
    )


def _fetch_unusual_options(
    symbols: list[str], min_volume: int, min_ratio: float, max_per_symbol: int
) -> list[UnusualOption]:
    results: list[UnusualOption] = []
    for sym in symbols:
        try:
            tk = yf.Ticker(sym)
            expiries = tk.options
            if not expiries:
                continue
            expiry = expiries[0]
            chain = tk.option_chain(expiry)
        except Exception:
            continue

        per_symbol: list[UnusualOption] = []
        for df, otype in [(chain.calls, "C"), (chain.puts, "P")]:
            for _, row in df.iterrows():
                try:
                    vol = int(row.get("volume") or 0)
                    oi = int(row.get("openInterest") or 0)
                except (ValueError, TypeError):
                    continue
                if vol < min_volume:
                    continue
                ratio = (vol / oi) if oi > 0 else float("inf")
                if ratio < min_ratio:
                    continue
                strike = float(row["strike"])
                per_symbol.append(
                    UnusualOption(
                        contract=f"{sym} {strike:g}{otype} {expiry}",
                        type=otype,
                        volume=vol,
                        open_interest=oi,
                    )
                )
        per_symbol.sort(key=lambda o: o.volume, reverse=True)
        results.extend(per_symbol[:max_per_symbol])

    results.sort(key=lambda o: (o.open_interest == 0, -o.vol_oi_ratio, -o.volume))
    return results
