"""Persistent, append-only forecast issuance and next-session settlement."""

import math
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import time
from functools import lru_cache

from src.config import ROOT
from src.data_pipeline.downloader import IST

DATABASE = ROOT / "data" / "forecast_ledger.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS forecasts (
    symbol TEXT NOT NULL,
    origin_session TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    model_version TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    forecast DOUBLE PRECISION NOT NULL,
    baseline DOUBLE PRECISION NOT NULL,
    target_session TEXT,
    actual DOUBLE PRECISION,
    settled_at TEXT,
    serving_policy TEXT NOT NULL DEFAULT 'ensemble',
    PRIMARY KEY (symbol, origin_session)
)
"""


def connect(database, dsn):
    if dsn is not None:
        import psycopg

        return psycopg.connect(dsn, connect_timeout=5)
    path = database or DATABASE
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path, timeout=15)


@lru_cache(maxsize=32)
def initialize(database, dsn):
    with closing(connect(database, dsn)) as connection, connection:
        if dsn is not None:
            connection.execute("SELECT pg_advisory_xact_lock(4020126)")
            connection.execute(SCHEMA)
            connection.execute("ALTER TABLE forecasts ADD COLUMN IF NOT EXISTS serving_policy TEXT NOT NULL DEFAULT 'ensemble'")
        else:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(SCHEMA)
            if not any(row[1] == "serving_policy" for row in connection.execute("PRAGMA table_info(forecasts)")):
                connection.execute("ALTER TABLE forecasts ADD COLUMN serving_policy TEXT NOT NULL DEFAULT 'ensemble'")


@contextmanager
def transaction(database=None):
    dsn = (os.environ.get("DATABASE_URL") or ("" if os.environ.get("PGHOST") else None)) if database is None else None
    if dsn is None and not (database or DATABASE).exists():
        initialize.cache_clear()
    initialize(database, dsn)
    with closing(connect(database, dsn)) as connection, connection:
        def execute(sql, parameters=()):
            if dsn is not None:
                sql = sql.replace("?", "%s")
            return connection.execute(sql, parameters)

        yield execute



def issue(symbol, origin_session, issued_at, version, digest, forecast, baseline, database=None, serving_policy="ensemble"):
    market_time = issued_at.astimezone(IST)
    if origin_session != market_time.date() or market_time.time() < time(15, 30):
        raise ValueError("Issue only after the close of the latest reported session on its trading date")
    if not all(math.isfinite(value) and value > 0 for value in (forecast, baseline)):
        raise ValueError("Forecast and baseline must be positive and finite")
    with transaction(database) as execute:
        result = execute(
            """INSERT INTO forecasts
               (symbol, origin_session, issued_at, model_version, input_sha256, forecast, baseline, serving_policy)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (symbol, origin_session) DO NOTHING""",
            (symbol, origin_session.isoformat(), issued_at.isoformat(timespec="seconds"),
             version, digest, forecast, baseline, serving_policy),
        )
        return bool(result.rowcount)


def settle(symbol, closes, observed_at, database=None):
    """Use the first reported close after issuance, rebased to the issuance price scale."""
    market_time = observed_at.astimezone(IST)
    completed = {date.date().isoformat(): float(close) for date, close in closes.items()
                 if date.date() < market_time.date()
                 or (date.date() == market_time.date() and market_time.time() >= time(15, 30))}
    dates = sorted(completed)
    with transaction(database) as execute:
        pending = execute(
            "SELECT origin_session, baseline FROM forecasts WHERE symbol=? AND target_session IS NULL",
            (symbol,),
        ).fetchall()
        count = 0
        for origin, baseline in pending:
            target = next((date for date in dates if date > origin), None)
            if target is None or origin not in completed:
                continue
            origin_close, target_close = completed[origin], completed[target]
            if not all(math.isfinite(value) and value > 0 for value in (origin_close, target_close)):
                continue
            result = execute(
                """UPDATE forecasts SET target_session=?, actual=?, settled_at=?
                   WHERE symbol=? AND origin_session=? AND target_session IS NULL""",
                (target, baseline * target_close / origin_close, observed_at.isoformat(timespec="seconds"),
                 symbol, origin),
            )
            count += result.rowcount
        return count


def history(symbol, database=None):
    with transaction(database) as execute:
        cursor = execute("SELECT * FROM forecasts WHERE symbol=? ORDER BY origin_session DESC", (symbol,))
        columns = [item[0] for item in cursor.description]
        return [dict(zip(columns, row)) for row in cursor]


def import_sqlite(source):
    """Copy the local ledger into configured PostgreSQL without rewriting existing entries."""
    if not (os.environ.get("DATABASE_URL") or os.environ.get("PGHOST")):
        raise ValueError("Set DATABASE_URL before running the migration")
    if not source.is_file():
        raise ValueError(f"SQLite source does not exist: {source}")
    with transaction(source) as read, transaction() as write:
        cursor = read("SELECT * FROM forecasts")
        columns = [item[0] for item in cursor.description]
        fields = ", ".join(columns)
        parameters = ", ".join("?" for _ in columns)
        count = 0
        for row in cursor:
            count += write(
                f"INSERT INTO forecasts ({fields}) VALUES ({parameters}) "
                "ON CONFLICT (symbol, origin_session) DO NOTHING", row,
            ).rowcount
        return count
