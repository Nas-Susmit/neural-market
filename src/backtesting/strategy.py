"""Strategy runs based on saved adjusted prices and dated walk-forward signals."""

import hashlib
from functools import lru_cache
from io import BytesIO

import pandas as pd

from src.backtesting.walkforward import simulate_signals, summarize_backtest, walk_forward_signals
from src.config import FACTORS, ROOT, SEQ_LEN
from src.data_pipeline.demo import demo_mode, demo_prices
from src.data_pipeline.preprocessor import create_features
from src.models.inference import model_location


@lru_cache(maxsize=24)
def snapshot_signals(raw, columns):
    prices = pd.read_csv(BytesIO(raw), index_col="Date", parse_dates=True)
    features = create_features(prices, legacy=False)
    return walk_forward_signals(features, list(columns), train_window=500, seq_len=SEQ_LEN)


def run_strategy(symbol, start, end, threshold_pct, cost_bps, capital):
    if demo_mode():
        raw = demo_prices(symbol).to_csv().encode()
        columns = tuple(FACTORS)
        version = "synthetic-demo"
    else:
        raw = (ROOT / "data" / "historical" / f"{symbol}.csv").read_bytes()
        _, metadata = model_location(symbol)
        if metadata is None:
            raise ValueError("The stock requires a versioned model feature schema")
        columns = tuple(metadata["features"])
        version = metadata["run"]
    signals = snapshot_signals(raw, columns)
    result = simulate_signals(signals.loc[str(start):str(end)], threshold_pct, cost_bps / 10000, capital)
    stats = summarize_backtest(result)
    stats["Trades"] = int(result.entered.sum())
    stats["Average daily turnover"] = float(result.entered.mean() * 2)
    return {
        "assumptions": {
            "symbol": symbol, "start": str(start), "end": str(end), "threshold_pct": threshold_pct,
            "cost_bps_per_side": cost_bps, "capital": capital, "feature_schema_run": version,
            "price_sha256": hashlib.sha256(raw).hexdigest(), "model": "Rolling XGBoost v1",
            "window_sessions": 500, "refit_every_sessions": 20,
        },
        "metrics": {name: float(value) for name, value in stats.items()},
        "sessions": result.rename_axis("date").reset_index().to_dict(orient="records"),
    }
