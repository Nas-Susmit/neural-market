import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from src.config import ROOT
from test_pipeline import prices


class DashboardTests(unittest.TestCase):
    def test_dashboard_renders_forecast_with_supplied_model(self):
        model = Mock()
        model.predict.return_value = [145.0]
        with (
            patch("src.data_pipeline.downloader.fetch_stock_data", return_value=prices(120)),
            patch("src.models.inference.model_location", return_value=(ROOT / "models" / "fixture", None)),
            patch("src.models.inference.load_model", return_value=model),
            patch("src.data_pipeline.preprocessor.get_stock_sentiment", return_value=0.0),
            patch("dashboard.ledger_views.read_forecasts", return_value=[]),
        ):
            app = AppTest.from_file(str(ROOT / "dashboard" / "app.py")).run(timeout=180)
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.error), 0)
        self.assertEqual(app.metric[1].label, "Next-session preview")
        self.assertNotEqual(app.metric[1].value, "Unavailable")


if __name__ == "__main__":
    unittest.main()
