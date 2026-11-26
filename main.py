"""Train and evaluate the NSE forecasting models."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error

from src.backtesting.walkforward import walk_forward_backtest
from src.config import FACTORS, PORTFOLIO_STOCKS, ROOT, SECTORS, SEQ_LEN
from src.data_pipeline.downloader import download_nse_stock
from src.data_pipeline.preprocessor import create_features
from src.models.ensemble import EnsembleModel
from src.models.train import create_sequences
from src.portfolio.optimizer import optimize_portfolio

STOCKS = [symbol for symbols in SECTORS.values() for symbol in symbols]


def train_for_symbol(symbol, raw):
    features = create_features(raw, legacy=False)
    X, y = create_sequences(features, FACTORS, seq_len=SEQ_LEN)
    if len(X) < 200:
        raise ValueError(f"Expected at least 200 sequences, received {len(X)}")
    validation_start = int(len(X) * 0.6)
    selection_start = int(len(X) * 0.7)
    test_start = int(len(X) * 0.8)
    reference = features.Close.to_numpy()[SEQ_LEN - 1:-1]
    target_return = 100 * (y / reference - 1)
    from tensorflow.keras.utils import set_random_seed

    set_random_seed(42)
    model = EnsembleModel(seq_len=SEQ_LEN, n_features=len(FACTORS))
    model.train_fast(X[:validation_start], target_return[:validation_start],
                     X[validation_start:selection_start], target_return[validation_start:selection_start])

    validation = slice(selection_start, test_start)
    prediction = reference[validation] * (1 + model.predict(X[validation]) / 100)
    baseline_error = np.abs(y[validation] - reference[validation])
    ensemble_error = np.abs(y[validation] - prediction)
    windows = np.array_split(np.arange(selection_start, test_start), 3)
    validation_windows = [
        {
            "start": str(features.index[SEQ_LEN + window[0]].date()),
            "end": str(features.index[SEQ_LEN + window[-1]].date()),
            "ensemble_mae": float(ensemble_error[window - selection_start].mean()),
            "baseline_mae": float(baseline_error[window - selection_start].mean()),
        }
        for window in windows
    ]
    serving_policy = "ensemble" if ensemble_error.mean() < baseline_error.mean() and sum(
        block["ensemble_mae"] < block["baseline_mae"] for block in validation_windows
    ) >= 2 else "last_close"

    lstm_return, xgb_return = model.predict_components(X[test_start:])
    lstm = reference[test_start:] * (1 + lstm_return / 100)
    xgb = reference[test_start:] * (1 + xgb_return / 100)
    actual = y[test_start:]
    dates = features.index[SEQ_LEN + test_start:]
    baseline = features.Close.shift(1).loc[dates]
    predictions = pd.DataFrame(
        {"Actual": actual, "Last close": baseline, "LSTM": lstm,
         "XGBoost": xgb, "Ensemble": (lstm + xgb) / 2}, index=dates,
    )
    metrics = {
        name: {"MAE (INR)": float(mean_absolute_error(actual, predictions[name])),
               "MAPE (%)": float(mean_absolute_percentage_error(actual, predictions[name]) * 100)}
        for name in ("Last close", "LSTM", "XGBoost", "Ensemble")
    }
    backtest = walk_forward_backtest(features, FACTORS, seq_len=SEQ_LEN,
                                     train_window=SEQ_LEN + test_start)

    run = uuid4().hex
    directory = ROOT / "models" / symbol / run
    directory.mkdir(parents=True)
    model.save(str(directory / "ensemble"))
    predictions.to_csv(directory / "evaluation.csv")
    backtest.to_csv(directory / "backtest.csv")
    metadata = {
        "run": run,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "features": FACTORS,
        "sequence_length": SEQ_LEN,
        "target": "return_pct",
        "serving_policy": serving_policy,
        "validation_windows": validation_windows,
        "training_data_sha256": hashlib.sha256(raw.to_csv().encode()).hexdigest(),
        "seed": 42,
        "evaluation_start": dates[0].date().isoformat(),
        "evaluation_end": dates[-1].date().isoformat(),
        "metrics": metrics,
    }
    (directory / "run.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    temporary = directory.parent / f"{run}.json"
    temporary.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    temporary.replace(directory.parent / "latest.json")
    print(pd.DataFrame(metrics).T.round(2).to_string(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stocks", nargs="+", choices=STOCKS, default=STOCKS)
    args = parser.parse_args()
    returns = {}
    failures = []
    for symbol in dict.fromkeys(args.stocks):
        print(f"Training {symbol}", flush=True)
        try:
            raw = download_nse_stock(symbol)
            train_for_symbol(symbol, raw)
            returns[symbol] = raw.Close.tail(127).pct_change()
        except Exception as exc:
            failures.append(symbol)
            print(f"{symbol} failed: {exc}", flush=True)
    if set(PORTFOLIO_STOCKS).issubset(returns):
        try:
            weights = optimize_portfolio(pd.DataFrame(returns)[PORTFOLIO_STOCKS].dropna())
            path = ROOT / "data" / "optimal_weights.csv"
            path.parent.mkdir(exist_ok=True)
            temporary = path.with_name(f"{uuid4().hex}.csv")
            weights.rename_axis("stock").rename("weight").to_csv(temporary)
            temporary.replace(path)
        except (ValueError, RuntimeError) as exc:
            print(f"Portfolio optimization failed: {exc}", flush=True)
            return 1
    print(f"Published {len(returns)} model runs. Failed: {', '.join(failures) or 'none'}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
