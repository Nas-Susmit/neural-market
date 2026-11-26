"""Shared stock universe and model input schema."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_SECTORS = {
    "IT": ["TCS", "INFY", "WIPRO", "HCLTECH"],
    "Energy": ["RELIANCE", "ONGC", "POWERGRID"],
    "Chemicals": ["UPL", "PIDILITIND"],
    "Banking": ["HDFCBANK", "ICICIBANK", "SBIN"],
    "Pharma": ["SUNPHARMA", "DRREDDY"],
}
NEW_SECTORS = {
    "Automotive": ["MARUTI", "M&M"],
    "Consumer goods": ["HINDUNILVR", "ITC"],
    "Telecom": ["BHARTIARTL"],
    "Metals": ["TATASTEEL"],
}
EXPANDED_SECTORS = {
    "IT": ["TECHM"],
    "Energy": ["NTPC", "IOC"],
    "Chemicals": ["SRF"],
    "Banking": ["AXISBANK", "KOTAKBANK", "INDUSINDBK"],
    "Pharma": ["CIPLA", "DIVISLAB"],
    "Automotive": ["EICHERMOT", "HEROMOTOCO", "BAJAJ-AUTO"],
    "Consumer goods": ["NESTLEIND", "BRITANNIA"],
    "Telecom": ["INDUSTOWER"],
    "Metals": ["JSWSTEEL", "HINDALCO"],
    "Financial services": ["BAJFINANCE", "BAJAJFINSV", "SBILIFE"],
    "Infrastructure": ["LT", "ULTRACEMCO", "GRASIM"],
    "Real estate": ["DLF", "GODREJPROP"],
}
SECTORS = {sector: stocks + EXPANDED_SECTORS.get(sector, [])
           for sector, stocks in {**CORE_SECTORS, **NEW_SECTORS}.items()}
SECTORS.update({sector: stocks for sector, stocks in EXPANDED_SECTORS.items() if sector not in SECTORS})
PORTFOLIO_STOCKS = [symbol for group in CORE_SECTORS.values() for symbol in group]
SEQ_LEN = 30
FEATURES = [
    "ret_1d", "ret_5d", "SMA_10", "SMA_20", "RSI", "MACD",
    "volatility", "vol_ratio", "price_pos", "sentiment",
]

FACTORS = FEATURES + ["ret_20d", "overnight_gap", "intraday_range", "sma50_distance"]
