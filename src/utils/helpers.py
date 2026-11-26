# src/utils/helpers.py
import pandas as pd
import numpy as np

def load_stock_data(symbol: str, data_dir="data/historical"):
    """Load CSV if exists, else download using yfinance"""
    import yfinance as yf
    from pathlib import Path
    path = Path(data_dir) / f"{symbol}.csv"
    if path.exists():
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        df = yf.download(f"{symbol}.NS", period="5y")
        df.columns = ['Open','High','Low','Close','Volume']
        df.to_csv(path)
    return df

def calculate_metrics(actual, predicted):
    from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error
    mae = mean_absolute_error(actual, predicted)
    mape = mean_absolute_percentage_error(actual, predicted) * 100
    return {'MAE': mae, 'MAPE': mape}