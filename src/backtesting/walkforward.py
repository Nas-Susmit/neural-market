"""Rolling XGBoost backtest using next-session open-to-close returns."""

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from src.models.train import create_sequences


def walk_forward_backtest(features, feature_cols, initial_capital=100000,
                          train_window=500, seq_len=30, cost_per_side=0.001):
    signals = walk_forward_signals(features, feature_cols, train_window=train_window, seq_len=seq_len)
    return simulate_signals(signals, cost_per_side=cost_per_side, initial_capital=initial_capital)


def walk_forward_signals(features, feature_cols, train_window=500, seq_len=30):
    if not seq_len < train_window < len(features):
        raise ValueError("Insufficient history for walk-forward backtest")

    rows = []
    first_test = train_window
    for i in range(first_test, len(features)):
        if (i - first_test) % 20 == 0:
            training = features.iloc[max(0, i - train_window):i]
            X, y = create_sequences(training, feature_cols, seq_len=seq_len)
            model = XGBRegressor(n_estimators=50, max_depth=4, n_jobs=2, random_state=42)
            prior = training.Close.to_numpy()[seq_len - 1:-1]
            model.fit(X.reshape(len(X), -1), 100 * (y / prior - 1))

        sequence = features[feature_cols].iloc[i - seq_len:i].to_numpy().reshape(1, -1)
        expected_return_pct = float(model.predict(sequence)[0])
        previous_close = features.Close.iloc[i - 1]
        session = features.iloc[i]
        rows.append((expected_return_pct, session.Open, session.Close, previous_close))
    return pd.DataFrame(rows, index=features.index[first_test:],
                        columns=["signal_pct", "open", "close", "previous_close"])


def simulate_signals(signals, threshold_pct=0.5, cost_per_side=0.001, initial_capital=100000):
    if signals.empty:
        raise ValueError("The selected range has no walk-forward signals")
    if not 0 <= cost_per_side < 1 or initial_capital <= 0:
        raise ValueError("Invalid transaction cost or starting capital")
    result = signals.copy()
    result["entered"] = result.signal_pct > threshold_pct
    result["strategy_factor"] = (result.close / result.open * (1 - cost_per_side) ** 2).where(result.entered, 1)
    benchmark_entry = result.previous_close.copy()
    benchmark_entry.iloc[0] = result.open.iloc[0]
    result["benchmark_factor"] = result.close / benchmark_entry
    result["Strategy"] = initial_capital * result.strategy_factor.cumprod()
    result["Buy and hold"] = initial_capital * result.benchmark_factor.cumprod()
    equity = result.Strategy
    result["drawdown"] = equity / equity.cummax().clip(lower=initial_capital) - 1
    return result



def summarize_backtest(result):
    returns = result.strategy_factor - 1
    volatility = returns.std(ddof=0)
    equity = result.strategy_factor.cumprod()
    drawdown = equity / equity.cummax().clip(lower=1) - 1
    return {
        "Strategy return": equity.iloc[-1] - 1,
        "Benchmark return": result.benchmark_factor.prod() - 1,
        "Max drawdown": drawdown.min(),
        "Sharpe ratio": np.sqrt(252) * returns.mean() / volatility if volatility > 0 else 0.0,
    }
