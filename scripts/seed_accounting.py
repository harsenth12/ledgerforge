
import csv
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import insert

from app.config import settings
from app.database import SessionLocal
from app.models import ChartOfAccount, JournalEntry, JournalLine


DATA_DIR = Path(settings.data_dir)


def read_csv(filename):
    with open(DATA_DIR / filename, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def clean(value):
    return value.strip() if value and value.strip() else None


def normalize_code(value):
    value = clean(value)
    if value and value.endswith(".0"):
        value = value[:-2]
    return value


def load_chart_of_accounts(db):
    rows = read_csv("chart_of_accounts.csv")

    for row in rows:
        row["account_code"] = normalize_code(row["account_code"])
        row["parent_code"] = normalize_code(row["parent_code"])
        row["is_group"] = clean(row["is_group"])
        row["is_active"] = clean(row["is_active"])

        db.merge(ChartOfAccount(**row))

    db.flush()
    print(f"Loaded {len(rows)} chart of accounts")


def load_journal_entries(db):
    rows = read_csv("journal_entries.csv")

    for row in rows:
        row["entry_date"] = date.fromisoformat(row["entry_date"])
        row["created_at"] = datetime.fromisoformat(row["created_at"])
        row["total_debit"] = Decimal(row["total_debit"])
        row["total_credit"] = Decimal(row["total_credit"])
        row["reversal_of_source_id"] = clean(row["reversal_of_source_id"])
        row["created_by"] = clean(row["created_by"])

        db.merge(JournalEntry(**row))

    db.flush()
    print(f"Loaded {len(rows)} journal entries")


def load_journal_lines(db):
    if db.query(JournalLine).first():
        raise RuntimeError(
            "Journal lines already exist. Refusing to reseed posted entries."
        )

    rows = read_csv("journal_lines.csv")

    for row in rows:
        row["line_no"] = int(row["line_no"])
        row["debit"] = Decimal(row["debit"])
        row["credit"] = Decimal(row["credit"])
        row["cost_center_department_id"] = clean(
            row["cost_center_department_id"]
        )
        row["line_description"] = clean(row["line_description"])

    db.execute(insert(JournalLine), rows)

    print(f"Loaded {len(rows)} journal lines")


def main():
    with SessionLocal() as db:
        try:
            load_chart_of_accounts(db)
            load_journal_entries(db)
            load_journal_lines(db)
            db.commit()
            print("Accounting CSV import completed successfully.")
        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    main()
