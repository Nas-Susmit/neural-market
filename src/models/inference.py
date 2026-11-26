"""Load saved model artifacts and prepare consistent inference inputs."""

import json

import numpy as np

from src.config import FACTORS, FEATURES, ROOT, SEQ_LEN
from src.data_pipeline.preprocessor import create_features


def model_location(symbol):
    directory = ROOT / "models" / symbol
    latest = directory / "latest.json"
    if not latest.exists():
        return ROOT / "models" / f"{symbol}_ensemble", None
    metadata = json.loads(latest.read_text(encoding="utf-8"))
    if metadata["features"] not in (FEATURES, FACTORS) or metadata["sequence_length"] != SEQ_LEN:
        raise ValueError("Unsupported saved model input schema")
    return directory / metadata["run"] / "ensemble", metadata


def load_model(prefix, n_features):
    from src.models.ensemble import EnsembleModel

    model = EnsembleModel(seq_len=SEQ_LEN, n_features=n_features)
    model.load(str(prefix))
    return model


def prepare_inputs(prices, symbol, metadata):
    columns = metadata["features"] if metadata else FEATURES
    features = create_features(prices, symbol=symbol, legacy=metadata is None)
    return features[columns].tail(SEQ_LEN).to_numpy(), columns


def forecast_price(model, sequence, close, metadata):
    if len(sequence) != SEQ_LEN or not np.isfinite(sequence).all():
        raise ValueError("Insufficient valid data for the forecast")
    prediction = float(model.predict(sequence[None, :, :])[0])
    if metadata and metadata.get("target") == "return_pct":
        prediction = close * (1 + prediction / 100)
    if not np.isfinite(prediction) or prediction <= 0:
        raise ValueError("Model produced an invalid closing price")
    return prediction
