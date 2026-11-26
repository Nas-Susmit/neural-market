"""Forecast ledger view shared by the dashboard and model performance page."""

import os
import sqlite3
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

from src.config import SECTORS
from src.models.ledger import history


def read_forecasts(symbol):
    endpoint = os.environ.get("FORECAST_API_URL")
    if endpoint:
        response = requests.get(f"{endpoint.rstrip('/')}/v1/forecasts/{quote(symbol, safe='')}", timeout=5)
        response.raise_for_status()
        return response.json()["forecasts"]
    return history(symbol)


def show_ledger(symbol):
    st.subheader(f"{symbol} forecast ledger")
    st.caption("Forecasts are recorded after the close and scored against the next reported trading session.")
    try:
        records = read_forecasts(symbol)
    except (OSError, ValueError, sqlite3.Error, requests.RequestException):
        st.error("Forecast history is temporarily unavailable.")
        return
    if not records:
        st.info("No forecasts have been issued yet. The first entry appears after a successful post-close job.")
        return

    result = pd.DataFrame(records)
    scored = result.dropna(subset=["actual"]).sort_values("target_session").copy()
    summary = st.columns(3)
    summary[0].metric("Scored forecasts", len(scored))
    summary[1].metric("Pending forecasts", len(result) - len(scored))
    if len(scored):
        errors = scored[["forecast", "baseline"]].sub(scored.actual, axis=0).abs()
        summary[2].metric("Model MAE (INR)", f"{errors.forecast.mean():.2f}",
                          delta=f"{errors.forecast.mean() - errors.baseline.mean():+.2f} vs baseline",
                          delta_color="inverse")
        errors.index = pd.to_datetime(scored.target_session)
        st.line_chart(errors.rolling(20, min_periods=1).mean().rename(
            columns={"forecast": "Model", "baseline": "Last close"}), y_label="Rolling MAE (INR)")
    st.dataframe(result, hide_index=True, width="stretch")


def show_model_performance():
    st.title("Model performance")
    symbol = st.selectbox("Stock", [symbol for symbols in SECTORS.values() for symbol in symbols])
    show_ledger(symbol)
