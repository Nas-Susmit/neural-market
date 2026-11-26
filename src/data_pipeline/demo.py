"""Deterministic, clearly labeled synthetic market data for the public demo."""

import hashlib
import os
from functools import lru_cache

import numpy as np
import pandas as pd


def demo_mode():
    return os.environ.get("MARKET_DATA_MODE", "research").strip().casefold() != "research"


@lru_cache(maxsize=24)
def demo_prices(symbol):
    seed = int.from_bytes(hashlib.sha256(symbol.encode()).digest()[:8], "little")
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end="2026-11-25", periods=1280)
    close = rng.uniform(180, 1800) * np.exp(np.cumsum(rng.normal(0.00045, 0.015, len(dates))))
    open_price = np.r_[close[0], close[:-1]] * np.exp(rng.normal(0, 0.005, len(dates)))
    spread = rng.uniform(0.001, 0.02, len(dates))
    return pd.DataFrame(
        {"Open": open_price, "High": np.maximum(open_price, close) * (1 + spread),
         "Low": np.minimum(open_price, close) * (1 - spread), "Close": close,
         "Volume": rng.integers(200000, 6000000, len(dates))},
        index=dates.rename("Date"),
    )
