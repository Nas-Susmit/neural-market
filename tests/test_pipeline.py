import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.backtesting.walkforward import summarize_backtest, walk_forward_backtest
from src.config import FACTORS
from src.data_pipeline.downloader import fetch_stock_data
from src.data_pipeline.preprocessor import create_features
from src.portfolio.optimizer import optimize_portfolio


def prices(size=90):
    close = np.linspace(100, 200, size)
    return pd.DataFrame(
        {"Close": close, "Open": close - 1, "Low": close - 2,
         "Volume": 200, "High": close + 1},
        index=pd.date_range("2024-01-01", periods=size),
    )


class PipelineTests(unittest.TestCase):
    def test_download_maps_columns_by_name_in_yahoo_multiindex(self):
        frame = prices(2)
        frame.columns = pd.MultiIndex.from_product([frame.columns, ["TCS.NS"]])
        with patch("src.data_pipeline.downloader.yf.download", return_value=frame):
            result = fetch_stock_data("TCS")
        self.assertEqual(result.Open.iloc[0], 99)
        self.assertEqual(result.Close.iloc[0], 100)

    def test_new_features_are_independent_of_future_prices(self):
        frame = prices()
        earlier = create_features(frame.iloc[:-10], legacy=False)
        full = create_features(frame, legacy=False)
        pd.testing.assert_frame_equal(earlier[FACTORS], full.loc[earlier.index, FACTORS])

    def test_walk_forward_uses_prior_session_and_applies_cost(self):
        frame = prices(10)
        with patch("src.backtesting.walkforward.XGBRegressor") as factory:
            model = factory.return_value
            model.predict.return_value = [1000]
            result = walk_forward_backtest(frame, ["Close"], train_window=6, seq_len=2)
        np.testing.assert_allclose(model.fit.call_args.args[1], 100 * (frame.Close.to_numpy()[2:6] / frame.Close.to_numpy()[1:5] - 1))
        self.assertEqual(model.predict.call_args_list[0].args[0][0, -1], frame.Close.iloc[5])
        self.assertAlmostEqual(result.strategy_factor.iloc[0], frame.Close.iloc[6] / frame.Open.iloc[6] * .999 ** 2)
        self.assertIn("Max drawdown", summarize_backtest(result))

    def test_portfolio_rejects_infeasible_bounds(self):
        with self.assertRaisesRegex(ValueError, "Allocation bounds"):
            optimize_portfolio(pd.DataFrame({"A": [.01, .02], "B": [.02, .01]}))


if __name__ == "__main__":
    unittest.main()
