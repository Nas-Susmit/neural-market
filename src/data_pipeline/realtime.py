# src/data_pipeline/realtime.py
import yfinance as yf

def get_live_price(symbol: str, exchange: str = "NS") -> float:
    """
    Fetch latest minute‑level price for NSE stock.
    Example: get_live_price("RELIANCE") -> 2450.75
    """
    ticker = f"{symbol}.{exchange}"
    stock = yf.Ticker(ticker)
    # Get last 5 minutes to ensure fresh data
    hist = stock.history(period="5d", interval="1m")
    if hist.empty:
        # fallback to daily close
        hist = stock.history(period="1d")
    return hist['Close'].iloc[-1]