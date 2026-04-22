"""Create sample SQLite database for local testing."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    db_path = base_dir / "company.db"
    sql_path = base_dir / "create_sample_db.sql"

    with sqlite3.connect(db_path) as conn:
        script = sql_path.read_text(encoding="utf-8")
        conn.executescript(script)
        conn.commit()

    print(f"Sample database created: {db_path}")


if __name__ == "__main__":
    main()

