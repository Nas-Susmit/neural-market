# src/models/train.py
import numpy as np
import pandas as pd

def create_sequences(df: pd.DataFrame, feature_cols: list, target_col: str = 'Close', seq_len: int = 30):
    """
    Creates sliding window sequences for supervised learning.
    Returns X (samples, seq_len, n_features) and y (target values).
    """
    data = df[feature_cols].values
    target = df[target_col].values
    X, y = [], []
    for i in range(seq_len, len(data)):
        X.append(data[i-seq_len:i])
        y.append(target[i])
    return np.array(X), np.array(y)