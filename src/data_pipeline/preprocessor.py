# src/data_pipeline/preprocessor.py
import pandas as pd
import numpy as np
from ..alternative_data.sentiment import get_stock_sentiment

def create_features(df: pd.DataFrame, symbol: str = None, *, legacy=True) -> pd.DataFrame:
    df = df.copy()
    # Returns
    df['ret_1d'] = df['Close'].pct_change()
    df['ret_5d'] = df['Close'].pct_change(5)
    # Moving averages
    for p in [5,10,20,50]:
        df[f'SMA_{p}'] = df['Close'].rolling(p).mean()
    # RSI
    delta = df['Close'].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100/(1+rs))
    # MACD
    ema12 = df['Close'].ewm(span=12).mean()
    ema26 = df['Close'].ewm(span=26).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_signal'] = df['MACD'].ewm(span=9).mean()
    # Volatility
    df['volatility'] = df['ret_1d'].rolling(20).std()
    # Volume ratio
    df['vol_ratio'] = df['Volume'] / df['Volume'].rolling(20).mean()
    # Price position in 20d range
    high_20 = df['High'].rolling(20).max()
    low_20 = df['Low'].rolling(20).min()
    df['price_pos'] = (df['Close'] - low_20) / (high_20 - low_20)
    
    if not legacy:
        df['sentiment'] = (df['ret_5d'] * 10).clip(-1, 1)
        df['ret_20d'] = df.Close.pct_change(20)
        df['overnight_gap'] = df.Open / df.Close.shift() - 1
        df['intraday_range'] = (df.High - df.Low) / df.Close
        df['sma50_distance'] = df.Close / df.SMA_50 - 1
        return df.replace([np.inf, -np.inf], np.nan).iloc[49:].ffill().fillna(0)

    # Sentiment (same value for all rows, but you could expand to daily sentiment)
    if symbol:
        try:
            sentiment_score = get_stock_sentiment(symbol)
        except Exception:
            sentiment_score = 0.0
        df['sentiment'] = sentiment_score
    else:
        df['sentiment'] = 0.0
    
    # Fill NaNs
    df = df.bfill().ffill().fillna(0)
    return df