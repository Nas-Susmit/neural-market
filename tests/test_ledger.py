import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from src.data_pipeline.downloader import IST
from src.models.ledger import history, issue, settle


class LedgerTests(unittest.TestCase):
    def test_issuance_settlement_and_holiday_gap(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "ledger.sqlite3"
            origin = date(2026, 1, 2)
            before_close = datetime(2026, 1, 2, 15, 29, tzinfo=IST)
            after_close = datetime(2026, 1, 2, 16, 0, tzinfo=IST)
            with self.assertRaises(ValueError):
                issue("TCS", origin, before_close, "v1", "digest", 102, 100, db)
            self.assertTrue(issue("TCS", origin, after_close, "v1", "digest", 102, 100, db))
            self.assertFalse(issue("TCS", origin, after_close, "v2", "different", 999, 100, db))
            bars = pd.Series([50, 51, 54], index=pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]))
            self.assertEqual(settle("TCS", bars, datetime(2026, 1, 5, 12, tzinfo=IST), db), 0)
            self.assertEqual(settle("TCS", bars, datetime(2026, 1, 6, 16, tzinfo=IST), db), 1)
            self.assertEqual(settle("TCS", bars, datetime(2026, 1, 7, 16, tzinfo=IST), db), 0)
            row = history("TCS", db)[0]
            self.assertEqual(row["target_session"], "2026-01-05")
            self.assertEqual(row["model_version"], "v1")
            self.assertEqual(row["actual"], 102)
