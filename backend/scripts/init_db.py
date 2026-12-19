"""Create the tables and load the sample data.

Usage:
    python scripts/init_db.py            # empty database: create tables and load sample data
    python scripts/init_db.py --no-seed  # tables only (no sample data)
    python scripts/init_db.py --reset    # DELETES everything in the public schema first

The connection string comes from DATABASE_URL (environment variable or .env file).
"""
import argparse
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop all existing tables first (destructive)")
    parser.add_argument("--no-seed", action="store_true", help="do not load the sample data")
    args = parser.parse_args()

    url = get_settings().database_url
    host = url.split("@")[-1]
    if args.reset:
        answer = input(f"This will DELETE ALL DATA in {host}. Type 'yes' to continue: ")
        if answer.strip().lower() != "yes":
            print("Cancelled.")
            return

    with psycopg.connect(url, autocommit=True) as conn:
        if args.reset:
            conn.execute("DROP SCHEMA public CASCADE")
            conn.execute("CREATE SCHEMA public")
            print("Schema reset.")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        print("Tables created.")
        if not args.no_seed:
            conn.execute((ROOT / "db" / "seed.sql").read_text())
            print("Sample data loaded (all rows are labelled as sample data).")


if __name__ == "__main__":
    main()
