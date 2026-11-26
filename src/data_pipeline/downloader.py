"""Yahoo Finance data loading for single NSE tickers."""
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import numpy as np
import pandas as pd
import yfinance as yf

from src.config import ROOT

IST = timezone(timedelta(hours=5, minutes=30))
PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def fetch_stock_data(symbol, period="5y", interval="1d"):
    ticker = f"{symbol}.NS"
    for attempt in range(2):
        try:
            frame = yf.download(
                ticker, period=period, interval=interval,
                auto_adjust=True, progress=False, timeout=20,
            )
            if isinstance(frame.columns, pd.MultiIndex):
                frame = frame.xs(ticker, axis=1, level=-1)
            frame = frame.loc[:, PRICE_COLUMNS].apply(pd.to_numeric, errors="coerce")
            frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
            frame = frame.loc[~frame.index.duplicated(keep="last")].sort_index()
            frame = frame.loc[(frame[PRICE_COLUMNS[:-1]] > 0).all(axis=1) & (frame.Volume >= 0)]
            now = datetime.now(IST)
            if interval == '1d' and (now.hour, now.minute) < (15, 30):
                frame = frame.loc[frame.index.date < now.date()]
            if frame.empty:
                raise ValueError("No valid OHLCV rows returned")
            frame.index.name = "Date"
            return frame
        except Exception as exc:
            if attempt == 1:
                raise RuntimeError(f"Unable to fetch market data for {ticker}") from exc
            time.sleep(2)


def save_snapshot(symbol, frame):
    directory = ROOT / "data" / "historical"
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"{uuid4().hex}.csv"
    frame.to_csv(temporary, index_label="Date")
    temporary.replace(directory / f"{symbol}.csv")


def load_snapshot(symbol):
    path = ROOT / "data" / "historical" / f"{symbol}.csv"
    frame = pd.read_csv(path, index_col="Date", parse_dates=True)
    if frame.empty:
        raise ValueError("Empty market snapshot")
    return frame, datetime.fromtimestamp(path.stat().st_mtime, IST)


def download_nse_stock(symbol, period="5y", interval="1d"):
    frame = fetch_stock_data(symbol, period, interval)
    if interval == "1d":
        save_snapshot(symbol, frame)
    return frame



def download_multiple_stocks(stocks):
    for symbol in stocks:
        download_nse_stock(symbol)
