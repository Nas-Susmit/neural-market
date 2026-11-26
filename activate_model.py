"""Activate a saved, validation-tested model run for a stock."""

import argparse
import json
from uuid import UUID, uuid4

from src.config import FACTORS, ROOT, SECTORS, SEQ_LEN


def activate(symbol, version):
    run_id = UUID(version).hex
    directory = ROOT / "models" / symbol
    run = directory / run_id
    metadata = json.loads((run / "run.json").read_text(encoding="utf-8"))
    if (
        metadata["run"] != run_id or metadata["features"] != FACTORS
        or metadata["sequence_length"] != SEQ_LEN
        or metadata.get("serving_policy") not in {"ensemble", "last_close"}
        or not all((run / name).is_file() for name in (
            "ensemble_lstm.h5", "ensemble_xgb.json", "ensemble_scaler.pkl",
            "evaluation.csv", "backtest.csv",
        ))
    ):
        raise ValueError("The model run is incomplete or does not match the serving schema")
    temporary = directory / f".{uuid4().hex}.json"
    temporary.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    temporary.replace(directory / "latest.json")
    return metadata["serving_policy"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol", choices=[symbol for group in SECTORS.values() for symbol in group])
    parser.add_argument("version")
    args = parser.parse_args()
    print(f"Activated {args.symbol} {args.version} with serving policy {activate(args.symbol, args.version)}")
