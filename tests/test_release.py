import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from forecast_api import SYMBOLS, StrategyRequest, forecasts, market, nav_history, research, strategy
from src.data_pipeline.downloader import IST
from src.models.ledger import history, import_sqlite, issue


class ReleaseTests(unittest.TestCase):
    def test_demo_api_exposes_entire_universe_without_private_data(self):
        with patch.dict(os.environ, {"MARKET_DATA_MODE": "demo"}):
            rows = market()
            self.assertEqual(len(rows), 45)
            self.assertEqual(len({row["sector"] for row in rows}), 12)
            self.assertEqual(len(research("M&M", 30)["prices"]), 30)
            self.assertEqual(forecasts("M&M")["forecasts"], [])
            self.assertGreater(len(nav_history(122639)["nav"]), 100)
            self.assertEqual(set(SYMBOLS), {row["symbol"] for row in rows})
            with self.assertRaises(HTTPException) as invalid:
                forecasts("UNKNOWN")
            self.assertEqual(invalid.exception.status_code, 404)

    def test_strategy_rebases_equity_and_validates_date_order(self):
        with patch.dict(os.environ, {"MARKET_DATA_MODE": "demo"}):
            request = StrategyRequest(symbol="TCS", start=date(2026, 11, 16), end=date(2026, 11, 25))
            result = strategy(request)
            self.assertGreater(len(result["sessions"]), 0)
            self.assertEqual(result["assumptions"]["feature_schema_run"], "synthetic-demo")
            self.assertEqual(len(result["assumptions"]["price_sha256"]), 64)
            self.assertTrue(all(row["drawdown"] <= 0 for row in result["sessions"]))
            with self.assertRaises(HTTPException):
                strategy(request.model_copy(update={"start": date(2026, 12, 1)}))

    @unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Requires a PostgreSQL test service")
    def test_postgres_migrates_sqlite_idempotently(self):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        dsn = os.environ["TEST_DATABASE_URL"]
        schema = f"test_{uuid4().hex}"
        with psycopg.connect(dsn, autocommit=True) as connection, tempfile.TemporaryDirectory() as directory:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                source = Path(directory) / "source.sqlite3"
                origin = date(2026, 1, 2)
                timestamp = datetime(2026, 1, 2, 16, tzinfo=IST)
                self.assertTrue(issue("TCS", origin, timestamp, "v1", "hash", 100, 100, source,
                                      serving_policy="last_close"))
                with patch.dict(os.environ, {"DATABASE_URL": make_conninfo(dsn, options=f"-csearch_path={schema}")}):
                    self.assertEqual(import_sqlite(source), 1)
                    self.assertEqual(import_sqlite(source), 0)
                    row = history("TCS")[0]
                    self.assertEqual(row["serving_policy"], "last_close")
                    self.assertEqual(row["forecast"], 100)
            finally:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
