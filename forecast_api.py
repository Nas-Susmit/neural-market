"""Neural Markets JSON API for the research terminal."""

import json
from contextlib import contextmanager
from datetime import date, datetime
from functools import lru_cache
from math import isfinite
from threading import BoundedSemaphore
from typing import Annotated, Literal

import pandas as pd
from fastapi import Body, FastAPI, HTTPException, Path, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints

from src.backtesting.strategy import run_strategy
from src.config import FACTORS, ROOT, SECTORS, SEQ_LEN
from src.data_pipeline.demo import demo_mode, demo_prices
from src.data_pipeline.downloader import IST, load_snapshot
from src.data_pipeline.preprocessor import create_features
from src.data_pipeline.quotes import INDICES, index_quotes, market_quotes
from src.data_pipeline.research import fund_catalog, fund_history, market_headlines, monthly_flows, stock_news
from src.models.inference import forecast_price, load_model, model_location, prepare_inputs
from src.models.ledger import history, transaction
from src.utils.finance import annualized_return, future_value, loan_payment
from src.utils.planning import calculate_plan

app = FastAPI(title="Neural Markets Research API", version="2.0", max_body_size=16 * 1024)
SYMBOLS = {symbol: sector for sector, stocks in SECTORS.items() for symbol in stocks}


_computation_slots = BoundedSemaphore(2)
_provider_slots = BoundedSemaphore(6)


@contextmanager
def work_slot(slots):
    if not slots.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="This service is busy. Please try again shortly.",
                            headers={"Retry-After": "5"})
    try:
        yield
    finally:
        slots.release()


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError):
    errors = [{key: item[key] for key in ("loc", "msg", "type")} for item in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def stock(symbol):
    ticker = symbol.upper()
    if ticker not in SYMBOLS:
        raise HTTPException(status_code=404, detail="Unknown stock symbol")
    return ticker


def load_prices(symbol):
    if demo_mode():
        prices = demo_prices(symbol)
        return prices, None
    try:
        return load_snapshot(symbol)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="No saved price data for this symbol") from exc


def records(frame):
    cleaned = frame.astype(object).where(frame.notna(), None)
    return jsonable_encoder(cleaned.rename_axis("date").reset_index().to_dict(orient="records"))


@app.get("/health")
def health():
    with transaction() as execute:
        execute("SELECT 1")
    return {"status": "ok"}


@app.get("/v1/config")
def config():
    return {"data_mode": "demo" if demo_mode() else "research"}


@app.get("/v1/portfolio")
def portfolio():
    path = ROOT / "data" / "optimal_weights.csv"
    if demo_mode() or not path.is_file():
        return []
    return pd.read_csv(path).to_dict(orient="records")


@app.get("/v1/indices")
def indices():
    if demo_mode():
        return [{"symbol": symbol, "name": name, "close": None} for symbol, name in INDICES.items()]
    with work_slot(_provider_slots):
        return index_quotes()


@app.get("/v1/market/news")
def market_news(period: Literal["today", "week"] = "today"):
    if demo_mode():
        return []
    with work_slot(_provider_slots):
        try:
            return market_headlines(period)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Market headlines are temporarily unavailable") from exc


@app.get("/v1/market")
def market():
    if not demo_mode():
        with work_slot(_provider_slots):
            return market_quotes()
    rows = []
    for symbol, sector in SYMBOLS.items():
        try:
            prices, fetched = load_prices(symbol)
        except HTTPException:
            rows.append({"symbol": symbol, "sector": sector, "close": None})
            continue
        close = prices.Close
        day_change = float(close.iloc[-1] / close.iloc[-2] - 1) if len(close) > 1 else None
        rows.append({"symbol": symbol, "sector": sector, "close": float(close.iloc[-1]),
                     "change": day_change, "session": str(close.index[-1].date()), "fetched_at": fetched})
    return rows


@app.get("/v1/status")
def status():
    if demo_mode():
        return {"as_of": None, "exchange_date": str(datetime.now(IST).date()), "symbols": {}}
    try:
        worker = json.loads((ROOT / "data" / "worker_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        worker = {"as_of": None, "symbols": {}}
    worker["exchange_date"] = str(datetime.now(IST).date())
    return worker


@app.get("/v1/forecast-scores")
def forecast_scores():
    totals = {sector: {"scored": 0, "model_error": 0.0, "baseline_error": 0.0}
              for sector in SECTORS}
    if not demo_mode():
        with transaction() as execute:
            for symbol, count, model_error, baseline_error in execute(
                """SELECT symbol, COUNT(actual), SUM(ABS(forecast - actual)),
                   SUM(ABS(baseline - actual)) FROM forecasts
                   WHERE actual IS NOT NULL GROUP BY symbol"""
            ):
                if symbol in SYMBOLS:
                    row = totals[SYMBOLS[symbol]]
                    row["scored"] += count
                    row["model_error"] += model_error
                    row["baseline_error"] += baseline_error
    return [
        {"sector": sector, "scored": row["scored"],
         "model_mae": row["model_error"] / row["scored"] if row["scored"] else None,
         "baseline_mae": row["baseline_error"] / row["scored"] if row["scored"] else None}
        for sector, row in totals.items()
    ]


@app.get("/v1/models/{symbol}/runs")
def model_runs(symbol: str):
    ticker = stock(symbol)
    if demo_mode():
        return {"active": None, "runs": []}
    _, active = model_location(ticker)
    directory = ROOT / "models" / ticker
    runs = []
    for path in directory.glob("*/run.json"):
        metadata = json.loads(path.read_text(encoding="utf-8"))
        runs.append(metadata)
    if active and not any(item["run"] == active["run"] for item in runs):
        runs.append(active)
    return {"active": active["run"] if active else None,
            "runs": sorted(runs, key=lambda item: item["trained_at"], reverse=True)}


@app.get("/v1/forecasts/{symbol}")
def forecasts(symbol: str):
    ticker = stock(symbol)
    return {"symbol": ticker, "forecasts": [] if demo_mode() else history(ticker)}


@app.get("/v1/stocks/{symbol}")
def research(symbol: str, sessions: int = Query(250, ge=20, le=1250)):
    ticker = stock(symbol)
    prices, fetched = load_prices(ticker)
    trends = create_features(prices, legacy=False)[["RSI", "SMA_20"]]
    price_history = records(prices.tail(sessions).join(trends))
    if demo_mode():
        return {"symbol": ticker, "sector": SYMBOLS[ticker], "fetched_at": None,
                "prices": price_history, "model": None, "backtest": []}
    prefix, metadata = model_location(ticker)
    backtest_path = prefix.parent / "backtest.csv"
    backtest = pd.read_csv(backtest_path, index_col=0, parse_dates=True) if metadata and backtest_path.is_file() else pd.DataFrame()
    return {"symbol": ticker, "sector": SYMBOLS[ticker], "fetched_at": fetched,
            "prices": price_history, "model": metadata,
            "backtest": records(backtest) if not backtest.empty else []}


@lru_cache(maxsize=20)
def model_for(prefix, size):
    return load_model(prefix, size)


@lru_cache(maxsize=20)
def synthetic_model(symbol):
    from xgboost import XGBRegressor
    from src.models.train import create_sequences

    prices = demo_prices(symbol)
    features = create_features(prices, legacy=False)
    X, y = create_sequences(features, FACTORS, seq_len=SEQ_LEN)
    prior = features.Close.to_numpy()[SEQ_LEN - 1:-1]
    model = XGBRegressor(n_estimators=40, max_depth=4, n_jobs=2, random_state=42)
    model.fit(X.reshape(len(X), -1), (y / prior - 1) * 100)
    return model, features[FACTORS].tail(SEQ_LEN).to_numpy()[None, :, :]


@app.get("/v1/stocks/{symbol}/preview")
def preview(symbol: str):
    ticker = stock(symbol)
    prices, _ = load_prices(ticker)
    reference = float(prices.Close.iloc[-1])
    with work_slot(_computation_slots):
        if demo_mode():
            xgb, sequence = synthetic_model(ticker)
            rate = float(xgb.predict(sequence.reshape(1, -1))[0])
            price = reference * (1 + rate / 100)
            policy = "synthetic XGBoost"
        else:
            prefix, metadata = model_location(ticker)
            policy = metadata.get("serving_policy", "ensemble") if metadata else "ensemble"
            if policy == "last_close":
                price = reference
            else:
                try:
                    sequence, names = prepare_inputs(prices, ticker, metadata)
                    price = forecast_price(model_for(str(prefix), len(names)), sequence, reference, metadata)
                except (OSError, ValueError) as exc:
                    raise HTTPException(status_code=422, detail="Forecast preview is unavailable") from exc
    return {"origin_session": str(prices.index[-1].date()), "price": price,
            "baseline": reference, "serving_policy": policy}


@app.get("/v1/stocks/{symbol}/shap")
def explanation(symbol: str):
    ticker = stock(symbol)
    prices, _ = load_prices(ticker)
    with work_slot(_computation_slots):
        from src.explainability.shap_explainer import contributions

        if demo_mode():
            from types import SimpleNamespace
            xgb, sequence = synthetic_model(ticker)
            return {"session": str(prices.index[-1].date()), "model_version": "synthetic-demo",
                    "unit": "percentage points",
                    "contributions": contributions(SimpleNamespace(xgb=xgb), sequence, FACTORS)}
        prefix, metadata = model_location(ticker)
        if metadata is None and not prefix.with_name(prefix.name + "_xgb.json").is_file():
            raise HTTPException(status_code=422, detail="Explainability is available once this stock has been trained")
        sequence, names = prepare_inputs(prices, ticker, metadata)
        if len(sequence) < 30:
            raise HTTPException(status_code=422, detail="Insufficient history for an explanation")
        model = model_for(str(prefix), len(names))
        return {"session": str(prices.index[-1].date()), "model_version": metadata["run"] if metadata else "bundled",
                "unit": "percentage points" if metadata and metadata.get("target") == "return_pct" else "INR",
                "contributions": contributions(model, sequence[None, :, :], names)}


@app.get("/v1/stocks/{symbol}/news")
def headlines(symbol: str):
    ticker = stock(symbol)
    if demo_mode():
        return []
    with work_slot(_provider_slots):
        try:
            return [{"published_at": published, "title": title, "publisher": publisher, "url": url}
                    for published, title, publisher, url in stock_news(ticker)
                    if url.startswith(("https://", "http://"))]
        except Exception as exc:
            raise HTTPException(status_code=503, detail="The news feed is unavailable") from exc


class StrategyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    symbol: str = Field(min_length=1, max_length=16)
    start: date
    end: date
    threshold_pct: float = Field(0.5, ge=-10, le=10)
    cost_bps: float = Field(10, ge=0, le=250)
    capital: float = Field(100000, ge=1, le=1e9)


@app.post("/v1/strategy")
def strategy(request: StrategyRequest):
    ticker = stock(request.symbol)
    if request.start > request.end:
        raise HTTPException(status_code=422, detail="Start must precede end")
    with work_slot(_computation_slots):
        try:
            return run_strategy(ticker, request.start, request.end, request.threshold_pct, request.cost_bps,
                                request.capital)
        except OSError as exc:
            raise HTTPException(status_code=422, detail="Saved price data is unavailable for this stock") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="No usable strategy data in the requested range") from exc


@app.get("/v1/funds")
def search_funds(q: str = Query(min_length=2, max_length=100)):
    if demo_mode():
        fund = {"code": 122639, "name": "Synthetic balanced fund (demo)"}
        return [fund] if q.strip().casefold() in fund["name"].casefold() or q.strip() == "122639" else []
    with work_slot(_provider_slots):
        try:
            query = q.strip().casefold()
            return [{"code": code, "name": name} for code, name in fund_catalog().items()
                    if query == str(code) or query in name.casefold()][:40] if query else []
        except Exception as exc:
            raise HTTPException(status_code=503, detail="The fund catalog is unavailable") from exc


@app.get("/v1/funds/nav/{code}")
def nav_history(code: Annotated[int, Path(ge=1, le=9_999_999)]):
    if demo_mode():
        if code != 122639:
            raise HTTPException(status_code=404, detail="Unknown demo fund")
        close = demo_prices("DEMO-FUND").Close
        nav = (close / close.iloc[0] * 10).rename("NAV").to_frame()
        return {"scheme": {"scheme_name": "Synthetic balanced fund (demo)",
                           "scheme_category": "Demonstration data"}, "nav": records(nav)}
    with work_slot(_provider_slots):
        try:
            meta, nav = fund_history(code)
            return {"scheme": meta, "nav": records(nav.to_frame())}
        except Exception as exc:
            raise HTTPException(status_code=503, detail="NAV is unavailable for this scheme") from exc


@app.get("/v1/funds/flows")
def flows():
    if demo_mode():
        return {"period": "Illustrative monthly flows", "source": "https://www.amfiindia.com/research-information/amfi-monthly",
                "categories": [{"Category": "Demo category", "Subscriptions": 350, "Redemptions": 225, "Net flows": 125}]}
    with work_slot(_provider_slots):
        try:
            period, url, report = monthly_flows()
            return {"period": period, "source": url, "categories": report.to_dict(orient="records")}
        except Exception as exc:
            raise HTTPException(status_code=503, detail="AMFI flows are unavailable") from exc


class CalculatorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    principal: float = Field(10000, ge=0, le=1e12)
    monthly: float = Field(5000, ge=0, le=1e12)
    annual_rate: float = Field(8, ge=-99, le=100)
    years: int = Field(10, ge=1, le=100)
    months: int = Field(60, ge=1, le=600)
    end_value: float = Field(15000, ge=0, le=1e12)


@app.post("/v1/calculators/{kind}")
def calculate(kind: str, values: CalculatorRequest):
    rate = values.annual_rate / 100
    if kind == "growth":
        return {"Projected value": future_value(values.principal, values.monthly, rate, values.years),
                "Total contributions": values.principal + values.monthly * 12 * values.years}
    if kind == "loan" and rate >= 0:
        payment = loan_payment(values.principal, rate, values.months)
        return {"Monthly payment": payment, "Total interest": payment * values.months - values.principal}
    if kind == "cagr" and values.principal >= 0.01:
        return {"Annualized return (%)": 100 * annualized_return(values.principal, values.end_value, values.years)}
    raise HTTPException(status_code=422, detail="Check the calculator and input ranges")


PlanningInputs = dict[Annotated[str, StringConstraints(max_length=40)], FiniteFloat]


@app.post("/v1/planning/{kind}")
def planning(kind: str, inputs: Annotated[PlanningInputs, Body(max_length=12)]):
    try:
        result = calculate_plan(kind, inputs)
        if not all(isfinite(item["value"]) for item in result):
            raise ValueError("The result is outside the supported numeric range")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ArithmeticError as exc:
        raise HTTPException(status_code=422, detail="The result is outside the supported numeric range") from exc
    return result
