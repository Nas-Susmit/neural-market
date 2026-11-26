"""Score existing forecasts and issue a fresh forecast after the NSE close."""

import argparse
import hashlib
from datetime import datetime, time
import json
from uuid import uuid4
from time import sleep

from src.config import ROOT, SECTORS
from src.data_pipeline.demo import demo_mode
from src.data_pipeline.downloader import IST, download_nse_stock
from src.models.inference import forecast_price, load_model, model_location, prepare_inputs
from src.models.ledger import history, issue, settle

STOCKS = [symbol for symbols in SECTORS.values() for symbol in symbols]


def run(symbol):
    prices = download_nse_stock(symbol)
    observed_at = datetime.now(IST)
    scored = settle(symbol, prices.Close, observed_at)
    origin = prices.index[-1].date()
    if origin != observed_at.date() or observed_at.time() < time(15, 30):
        return "waiting", f"Scored {scored}. Waiting for today's completed session to issue."
    if any(row["origin_session"] == origin.isoformat() for row in history(symbol)):
        return "recorded", f"Scored {scored}. Today's forecast is already recorded."
    prefix, metadata = model_location(symbol)
    if metadata is None:
        return "prices only", f"Scored {scored}. Daily prices refreshed. Forecast model pending training."
    sequence, columns = prepare_inputs(prices, symbol, metadata)
    close = float(prices.Close.iloc[-1])
    policy = metadata.get("serving_policy", "ensemble")
    if policy == "last_close":
        prediction = close
    else:
        model = load_model(prefix, len(columns))
        prediction = forecast_price(model, sequence, close, metadata)
    digest = hashlib.sha256(sequence.astype("<f8").tobytes()).hexdigest()
    issued = issue(symbol, origin, datetime.now(IST), metadata["run"], digest, prediction, close, serving_policy=policy)
    return "recorded", f"Scored {scored}. Forecast {'issued' if issued else 'already recorded'}."


def report_cycle(statuses):
    directory = ROOT / "data"
    directory.mkdir(exist_ok=True)
    path = directory / "worker_status.json"
    temp = directory / f".worker-{uuid4().hex}.json"
    temp.write_text(json.dumps({"as_of": datetime.now(IST).isoformat(), "symbols": statuses}),
                    encoding="utf-8")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stocks", nargs="+", choices=STOCKS, default=STOCKS)
    parser.add_argument("--watch", action="store_true", help="Run after the close while this process is active")
    args = parser.parse_args()
    if demo_mode():
        print("Synthetic demo mode: the worker will not issue live forecasts.", flush=True)
        while args.watch:
            sleep(3600)
        return 0
    symbols = list(dict.fromkeys(args.stocks))
    completed = {}
    statuses = {}
    while True:
        now = datetime.now(IST)
        failed = False
        if not args.watch or (now.weekday() < 5 and time(15, 45) <= now.time() < time(20)):
            for symbol in symbols:
                if completed.get(symbol) == now.date():
                    continue
                try:
                    state, message = run(symbol)
                    if state != "waiting":
                        completed[symbol] = now.date()
                    statuses[symbol] = {"state": state, "message": message}
                    print(f"{symbol}: {message}", flush=True)
                except Exception as exc:
                    failed = True
                    statuses[symbol] = {"state": "failed", "message": type(exc).__name__}
                    print(f"{symbol}: {exc}", flush=True)
            report_cycle(statuses)
        if not args.watch:
            return int(failed)
        sleep(600)


if __name__ == "__main__":
    raise SystemExit(main())
