import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import URL


def test_fresh_migrations_create_vendor_and_expense_tables(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    database_path = tmp_path / "fresh-migrations.db"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = URL.create(
        "sqlite",
        database=str(database_path),
    ).render_as_string(hide_password=False)
    environment["APP_ENV"] = "development"

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=repo_root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    with sqlite3.connect(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert {"vendors", "expense_bills"} <= tables
