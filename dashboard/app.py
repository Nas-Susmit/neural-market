"""Streamlit interface for Neural Markets."""

import logging
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

project_root = str(Path(__file__).resolve().parents[1])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.backtesting.walkforward import summarize_backtest
from dashboard.ledger_views import show_ledger, show_model_performance
from dashboard.research_views import show_calculators, show_funds, show_learn, show_news
from src.config import FACTORS, FEATURES, ROOT, SECTORS
from src.data_pipeline.downloader import IST, fetch_stock_data, load_snapshot
from src.data_pipeline.preprocessor import create_features
from src.models.inference import forecast_price, load_model as load_saved_model, model_location, prepare_inputs

LABELS = {
    "ret_1d": "1-day return", "ret_5d": "5-day return",
    "vol_ratio": "Volume ratio", "price_pos": "Price position",
    "volatility": "Volatility", "sentiment": "Price momentum",
    "ret_20d": "20-session return", "overnight_gap": "Overnight gap",
    "intraday_range": "Intraday range", "sma50_distance": "Distance from 50-session average",
}


@st.cache_data(ttl=900, show_spinner=False)
def load_prices(symbol):
    return fetch_stock_data(symbol, period="5y"), datetime.now(IST)


@st.cache_resource(max_entries=20, show_spinner=False)
def load_model(prefix, n_features):
    return load_saved_model(prefix, n_features)


def plot_prices(prices, features):
    chart = go.Figure(go.Candlestick(
        x=prices.index, open=prices.Open, high=prices.High, low=prices.Low,
        close=prices.Close, name="Daily price",
        increasing_line_color="#18573f", decreasing_line_color="#9d302d",
    ))
    chart.add_scatter(x=features.index, y=features.SMA_20, name="20-session average",
                      line={"color": "#2f4d85", "width": 2})
    chart.update_layout(
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", font_color="#191714",
        yaxis_gridcolor="#e8e0d2", height=470, margin={"l": 12, "r": 12, "t": 24, "b": 16},
        xaxis_rangeslider_visible=False, hovermode="x unified",
        yaxis_title="Adjusted price (INR)", legend={"orientation": "h"},
    )
    st.plotly_chart(chart, width="stretch")


def show_evaluation(directory, metadata, symbol):
    if metadata is None:
        st.info(f"Run main.py --stocks {symbol} to generate a held-out evaluation.")
        return
    start, end = metadata["evaluation_start"], metadata["evaluation_end"]
    st.caption(f"Held-out sessions from {start} through {end}. Lower error is better.")
    metrics = pd.DataFrame(metadata["metrics"]).T
    st.dataframe(metrics.style.format("{:.2f}"), width="stretch")
    baseline = metrics.loc["Last close", "MAE (INR)"]
    winners = metrics.index[metrics["MAE (INR)"] < baseline].tolist()
    st.write("Lower MAE than last close: " + (", ".join(winners) if winners else "none"))
    predictions = pd.read_csv(directory / "evaluation.csv", index_col=0, parse_dates=True)
    st.line_chart(predictions[["Actual", "Ensemble", "Last close"]], y_label="INR")


def show_backtest(directory, metadata):
    if metadata is None:
        st.info("Retrain this stock to generate a walk-forward backtest.")
        return
    backtest = pd.read_csv(directory / "backtest.csv", index_col=0, parse_dates=True)
    metrics = summarize_backtest(backtest)
    st.caption("XGBoost signal with refits every 20 sessions, next-session open-to-close execution, "
               "and 0.10% transaction costs per side. The benchmark tracks buy and hold before costs over the same sessions.")
    for column, (name, value) in zip(st.columns(4), metrics.items()):
        column.metric(name, f"{value:.2f}" if name == "Sharpe ratio" else f"{value:.2%}")
    st.caption(f"{backtest.index[0]:%d %b %Y} to {backtest.index[-1]:%d %b %Y} | "
               f"{int(backtest.entered.sum())} trades over {len(backtest)} sessions")
    st.line_chart(backtest[["Strategy", "Buy and hold"]], y_label="Simulated capital (INR)")
    st.download_button("Download backtest", backtest.to_csv(),
                       file_name=f"{directory.parent.name}-backtest.csv", mime="text/csv")


st.set_page_config(page_title="Neural Markets", page_icon="📈", layout="wide")
page = st.sidebar.radio("Explore", ["Stocks", "Model performance", "Mutual funds", "Learn", "Calculators"])
if page != "Stocks":
    {"Mutual funds": show_funds, "Learn": show_learn, "Calculators": show_calculators,
     "Model performance": show_model_performance}[page]()
    st.stop()

st.sidebar.header("Stock selection")
sector = st.sidebar.selectbox("Sector", SECTORS)
symbol = st.sidebar.selectbox("Stock", SECTORS[sector])
st.title(f"{symbol} · Neural Markets")
st.caption(f"NSE / {sector} · Daily market data from Yahoo Finance")

try:
    with st.spinner("Fetching market history"):
        prices, fetched_at = load_prices(symbol)
except RuntimeError:
    logging.exception("Market data download failed")
    try:
        prices, fetched_at = load_snapshot(symbol)
    except (OSError, ValueError):
        st.error("Yahoo Finance data is unavailable. Check your connection and retry.")
        if st.button("Retry"):
            load_prices.clear()
            st.rerun()
        st.stop()
    st.warning("Yahoo Finance is unavailable. Showing the saved market snapshot.")
    if st.button("Retry"):
        load_prices.clear()
        st.rerun()

metadata = None
model = None
try:
    prefix, metadata = model_location(symbol)
    with st.spinner("Loading forecast model"):
        model = load_model(str(prefix), len(metadata["features"] if metadata else FEATURES))
except Exception:
    logging.exception("Model load failed")
    st.warning(f"Forecast model unavailable. Run main.py --stocks {symbol} to regenerate it.")

sequence, model_features = prepare_inputs(prices, symbol, metadata)
close = prices.Close.iloc[-1]
forecast = None
if model is not None:
    try:
        forecast = forecast_price(model, sequence, close, metadata)
    except Exception:
        logging.exception("Prediction failed")

cols = st.columns(3)
cols[0].metric("Last adjusted close", f"₹{close:,.2f}")
cols[1].metric("Next-session preview", f"₹{forecast:,.2f}" if forecast is not None else "Unavailable",
               delta=f"{forecast / close - 1:+.2%} vs. last close" if forecast is not None else None,
               delta_color="off")
trained = (datetime.fromisoformat(metadata["trained_at"]).astimezone(IST).strftime("%d %b %Y")
           if metadata else "Bundled model" if model is not None else "Unavailable")
cols[2].metric("Model trained", trained)
st.caption(f"Latest session {prices.index[-1]:%d %b %Y} · Data fetched {fetched_at:%d %b %Y, %H:%M} IST")

overview, headlines, evaluation, explanation, backtest, portfolio = st.tabs(
    ["Price and trends", "News", "Evaluation", "SHAP explanation", "Backtest", "Portfolio"]
)
directory = prefix.parent if metadata is not None else None
with overview:
    lookback = st.radio("Sessions", [60, 120, 250, 500, 1250], index=2, horizontal=True)
    shown = prices.tail(lookback)
    trend = create_features(prices, legacy=False).reindex(shown.index)
    plot_prices(shown, trend)
    st.bar_chart(shown.Volume.rename("Shares traded"), y_label="Shares traded")
    st.line_chart(trend.RSI.rename("14-session RSI"), y_label="RSI")
    latest_factors = trend.iloc[-1].reindex(FACTORS[-4:]).dropna()
    for column, (key, value) in zip(st.columns(4), latest_factors.items()):
        column.metric(LABELS[key], f"{value:+.2%}")
with headlines:
    st.caption("Headlines for the selected stock, ordered by publication time.")
    if st.toggle("Show latest headlines"):
        show_news(symbol)
with evaluation:
    show_evaluation(directory, metadata, symbol)
    show_ledger(symbol)
with explanation:
    st.caption("SHAP contributions for the XGBoost component of the next-session forecast.")
    if forecast is not None and st.toggle("Show feature contributions"):
        try:
            import matplotlib.pyplot as plt
            from src.explainability.shap_explainer import explain_prediction

            unit = "percentage points" if metadata and metadata.get("target") == "return_pct" else "INR"
            figure = explain_prediction(model, sequence[None, :, :],
                                        [LABELS.get(feature, feature) for feature in model_features], unit=unit)
            st.pyplot(figure)
            plt.close(figure)
        except Exception:
            logging.exception("SHAP explanation failed")
            st.warning("Feature contributions could not be calculated.")
    elif forecast is None:
        st.info("A forecast is required to calculate feature contributions.")
with backtest:
    show_backtest(directory, metadata)
with portfolio:
    weights_path = ROOT / "data" / "optimal_weights.csv"
    if weights_path.exists():
        weights = pd.read_csv(weights_path)
        weights["Allocation (%)"] = weights["weight"] * 100
        st.caption("Saved weights for the original 14-stock portfolio universe.")
        st.bar_chart(weights, x="stock", y="Allocation (%)")
    else:
        st.info("Train the full stock universe to generate portfolio weights.")
