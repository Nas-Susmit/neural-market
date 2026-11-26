"""Copy the local SQLite forecast ledger to DATABASE_URL."""

import argparse
from pathlib import Path

from src.models.ledger import DATABASE, import_sqlite

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DATABASE)
    args = parser.parse_args()
    print(f"Imported {import_sqlite(args.source)} forecasts")
