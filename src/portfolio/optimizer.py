# src/portfolio/optimizer.py
import numpy as np
import pandas as pd
from scipy.optimize import minimize

def portfolio_volatility(weights, cov_matrix):
    return np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights)))

def neg_sharpe(weights, mean_returns, cov_matrix, risk_free_rate=0.05):
    port_return = np.sum(mean_returns * weights)
    port_vol = portfolio_volatility(weights, cov_matrix)
    if port_vol == 0:
        return 0
    # Add small penalty for extreme weights (L2 regularization)
    penalty = 0.01 * np.sum(weights**2)
    return -(port_return - risk_free_rate) / port_vol + penalty

def optimize_portfolio(returns_df: pd.DataFrame, risk_free_rate=0.05, max_weight=0.3):
    """
    Returns optimal weights with max weight = max_weight (e.g., 0.3 = 30%)
    """
    num_assets = len(returns_df.columns)
    minimum = 0.05
    if not num_assets * minimum <= 1 <= num_assets * max_weight:
        raise ValueError("Allocation bounds cannot satisfy a fully invested portfolio")
    if len(returns_df) < 2 or not np.isfinite(returns_df.to_numpy()).all():
        raise ValueError("Portfolio requires at least two complete, finite daily returns")

    mean_returns = returns_df.mean() * 252
    cov_matrix = returns_df.cov() * 252
    result = minimize(
        neg_sharpe, np.repeat(1 / num_assets, num_assets),
        args=(mean_returns, cov_matrix, risk_free_rate), method="SLSQP",
        bounds=[(minimum, max_weight)] * num_assets,
        constraints={"type": "eq", "fun": lambda weights: weights.sum() - 1},
    )
    if not result.success or not np.isclose(result.x.sum(), 1):
        raise RuntimeError(f"Portfolio optimization failed: {result.message}")
    return pd.Series(result.x, index=returns_df.columns)
