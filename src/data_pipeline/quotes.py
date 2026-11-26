"""Intraday market-board quotes kept separate from closed-session model inputs."""

import logging
from datetime import datetime, time
from time import monotonic
from threading import Lock

import numpy as np
import pandas as pd
import yfinance as yf

from src.config import SECTORS
from src.data_pipeline.downloader import IST, load_snapshot

INDICES = {"^NSEI": "NIFTY 50", "^BSESN": "SENSEX", "^NSEBANK": "BANK NIFTY"}
STOCKS = {symbol: sector for sector, group in SECTORS.items() for symbol in group}
_CACHE = {}
_LOCKS = {"stocks": Lock(), "indices": Lock()}


def latest_quote(close, now):
    close = pd.to_numeric(close, errors="coerce")
    close = close.loc[np.isfinite(close) & (close > 0)].sort_index()
    if len(close) < 2:
        return None
    session = close.index[-1].date()
    return {
        "close": float(close.iloc[-1]),
        "change": float(close.iloc[-1] / close.iloc[-2] - 1),
        "session": session.isoformat(),
        "provisional": session == now.date() and now.time() < time(15, 30),
        "fetched_at": now.isoformat(),
    }


def quote_batch(tickers, now):
    data = yf.download(tickers, period="5d", interval="1d", auto_adjust=True, progress=False,
                       group_by="ticker", multi_level_index=True, threads=4, timeout=8)
    found = {}
    for ticker in tickers:
        if ticker in data.columns.get_level_values(0):
            quote = latest_quote(data[ticker]["Close"], now)
            if quote:
                found[ticker] = quote
    return found


def refresh_quotes(kind):
    with _LOCKS[kind]:
        stamp, previous = _CACHE.get(kind, (float("-inf"), {}))
        if monotonic() - stamp < 180:
            return previous
        tickers = list(INDICES) if kind == "indices" else [f"{symbol}.NS" for symbol in STOCKS]
        fresh = {}
        now = datetime.now(IST)
        try:
            fresh = quote_batch(tickers, now)
        except Exception:
            logging.exception("Daily market quotes failed")
        quotes = {**previous, **fresh}
        _CACHE[kind] = (monotonic(), quotes)
        return quotes


def market_quotes():
    current = refresh_quotes("stocks")
    rows = []
    for symbol, sector in STOCKS.items():
        quote = current.get(f"{symbol}.NS")
        try:
            history, fetched_at = load_snapshot(symbol)
            snapshot = latest_quote(history.Close, fetched_at)
            if snapshot and (not quote or snapshot["session"] > quote["session"]):
                quote = {**snapshot, "provisional": False}
        except (OSError, ValueError):
            pass
        rows.append({"symbol": symbol, "sector": sector, **(quote or {"close": None})})
    return rows


def index_quotes():
    quotes = refresh_quotes("indices")
    return [{"symbol": ticker, "name": name, **quotes.get(ticker, {"close": None})}
            for ticker, name in INDICES.items()]
