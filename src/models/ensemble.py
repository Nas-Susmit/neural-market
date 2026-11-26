# src/models/ensemble.py
import numpy as np
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout, BatchNormalization
from tensorflow.keras.callbacks import EarlyStopping
import xgboost as xgb
from sklearn.preprocessing import MinMaxScaler
import joblib

class EnsembleModel:
    def __init__(self, seq_len=30, n_features=9):
        self.seq_len = seq_len
        self.n_features = n_features
        self.lstm = None
        self.xgb = None
        self.scaler = MinMaxScaler()
    
    def _build_lstm(self):
        model = Sequential([
            LSTM(64, return_sequences=True, input_shape=(self.seq_len, self.n_features), dropout=0.2),
            BatchNormalization(),
            LSTM(32, dropout=0.2),
            BatchNormalization(),
            Dense(16, activation='relu'),
            Dropout(0.3),
            Dense(1)
        ])
        model.compile(optimizer='adam', loss='huber', metrics=['mae'])
        return model
    
    def train_fast(self, X, y, X_val, y_val):
        X_flat = X.reshape(-1, self.n_features)
        self.scaler.fit(X_flat)
        X_scaled = self.scaler.transform(X_flat).reshape(X.shape)
        X_val_scaled = self.scaler.transform(X_val.reshape(-1, self.n_features)).reshape(X_val.shape)
    
        self.lstm = self._build_lstm()
        early_stop = EarlyStopping(patience=3, restore_best_weights=True)
        self.lstm.fit(X_scaled, y, validation_data=(X_val_scaled, y_val),
                  epochs=20, batch_size=32, verbose=0, callbacks=[early_stop])
    
        self.xgb = xgb.XGBRegressor(n_estimators=50, max_depth=5, learning_rate=0.05, verbosity=0, n_jobs=2, random_state=42)
        self.xgb.fit(X.reshape(X.shape[0], -1), y)

    def predict_components(self, X):
        X_scaled = self.scaler.transform(X.reshape(-1, self.n_features)).reshape(X.shape)
        lstm_pred = self.lstm.predict(X_scaled, verbose=0).flatten()
        xgb_pred = self.xgb.predict(X.reshape(X.shape[0], -1))
        return lstm_pred, xgb_pred

    def predict(self, X):
        lstm_pred, xgb_pred = self.predict_components(X)
        return (lstm_pred + xgb_pred) / 2
    
    def save(self, path_prefix):
        self.lstm.save(f"{path_prefix}_lstm.h5")
        self.xgb.save_model(f"{path_prefix}_xgb.json")
        joblib.dump(self.scaler, f"{path_prefix}_scaler.pkl")
    
    def load(self, path_prefix):
        from tensorflow.keras.models import load_model
        self.lstm = load_model(f"{path_prefix}_lstm.h5", compile=False)
        self.xgb = xgb.XGBRegressor()
        self.xgb.load_model(f"{path_prefix}_xgb.json")
        self.scaler = joblib.load(f"{path_prefix}_scaler.pkl")