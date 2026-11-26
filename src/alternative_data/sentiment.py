# src/alternative_data/sentiment.py
import yfinance as yf
import numpy as np
import pandas as pd
from src.config import ROOT
import json

CACHE_DIR = ROOT / "data" / "sentiment_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def get_stock_sentiment(symbol: str, force_refresh=False):
    """
    Returns a synthetic sentiment score based on recent price trend.
    Real implementation would use FinBERT on news headlines.
    """
    cache_file = CACHE_DIR / f"{symbol}_sentiment.json"
    if not force_refresh and cache_file.exists():
        with open(cache_file, 'r') as f:
            return json.load(f)['sentiment']
    
    # Compute trend-based sentiment (proxy)
    ticker = yf.Ticker(f"{symbol}.NS")
    hist = ticker.history(period="1mo")
    if len(hist) < 5:
        sentiment = 0.0
    else:
        # Calculate 5-day momentum
        momentum = (hist['Close'].iloc[-1] / hist['Close'].iloc[-5] - 1)
        # Map momentum (-0.1..0.1) to sentiment (-1..1)
        sentiment = np.clip(momentum * 10, -1, 1)
    
    with open(cache_file, 'w') as f:
        json.dump({'sentiment': float(sentiment)}, f)
    return sentiment