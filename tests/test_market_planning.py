import unittest
from datetime import datetime
from unittest.mock import patch

import pandas as pd

from src.data_pipeline.downloader import IST
from src.data_pipeline.quotes import latest_quote
from src.data_pipeline.research import _market_headlines
from src.utils.planning import calculate_plan


class MarketAndFinanceTests(unittest.TestCase):
    def test_intraday_quotes_use_last_two_valid_closes(self):
        marks = pd.Series([100, float("nan"), 104],
                          index=pd.to_datetime(["2026-11-24", "2026-11-25", "2026-11-26"]))
        intraday = latest_quote(marks, datetime(2026, 11, 26, 11, tzinfo=IST))
        self.assertTrue(intraday["provisional"])
        self.assertEqual(intraday["session"], "2026-11-26")
        self.assertAlmostEqual(intraday["change"], 0.04)
        self.assertFalse(latest_quote(marks, datetime(2026, 11, 26, 16, tzinfo=IST))["provisional"])

    def test_indian_market_news_uses_ist_date_and_deduplicates(self):
        from datetime import timedelta

        now = datetime.now(IST)
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        old = today - timedelta(days=1)
        items = [
            (today, "Nifty rises - Example", "Example", "https://example.com/one"),
            (today, "Nifty rises", "Source", "https://example.com/two"),
            (old, "Sensex closes lower", "Example", "https://example.com/three"),
        ]
        _market_headlines.cache_clear()
        try:
            with patch("src.data_pipeline.research.google_news", return_value=items):
                self.assertEqual(len(_market_headlines("today", 1)), 1)
                self.assertEqual(len(_market_headlines("week", 1)), 2)
        finally:
            _market_headlines.cache_clear()

    def test_planning_handles_zero_interest_and_entered_tax_only(self):
        loan = calculate_plan("loan", {"principal": 1200, "months": 12, "rate": 0})
        self.assertEqual(loan[0]["value"], 100)
        tax = calculate_plan("tax", {"income": 500, "deductions": 100, "rate": 10, "withholding": 20})
        self.assertEqual(tax[-1]["value"], 20)
        payoff = calculate_plan("debt-payoff", {"principal": 1200, "rate": 0, "payment": 100})
        self.assertEqual(payoff[0]["value"], 12)
        with self.assertRaisesRegex(ValueError, "exceed"):
            calculate_plan("debt-payoff", {"principal": 1200, "rate": 12, "payment": 10})

    def test_goal_and_inflation_use_monthly_compounding(self):
        goal = calculate_plan("goal", {"years": 1, "goal": 2200, "saved": 1000, "rate": 0})
        self.assertEqual(goal[0]["value"], 100)
        result = calculate_plan("inflation", {"amount": 100, "rate": 10, "inflation": 10, "years": 2})
        self.assertAlmostEqual(result[0]["value"], 0)
        self.assertAlmostEqual(result[1]["value"], 121)
