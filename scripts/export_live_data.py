"""Export payroll and accounting tables for local integrity verification."""

import argparse
import csv
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import (
    ChartOfAccount,
    Employee,
    Invoice,
    JournalEntry,
    JournalLine,
    PayrollItem,
    PayrollRun,
)


EXPORT_MODELS = {
    "chart_of_accounts": ChartOfAccount,
    "journal_entries": JournalEntry,
    "journal_lines": JournalLine,
    "payroll_runs": PayrollRun,
    "payroll_items": PayrollItem,
    "invoices": Invoice,
    "employees": Employee,
}


def csv_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if value is None:
        return ""
    return value


def export_live_data(output_dir: Path) -> int:
    target = output_dir.expanduser().resolve()
    source = Path(settings.data_dir).expanduser().resolve()
    if target == source:
        raise ValueError("Export directory must not overwrite the seed data directory")

    target.mkdir(parents=True, exist_ok=True)
    exported = 0

    with SessionLocal() as db:
        for filename, model in EXPORT_MODELS.items():
            columns = list(model.__table__.columns)
            primary_key = [column for column in columns if column.primary_key]
            statement = select(model).order_by(*primary_key)
            records = db.scalars(statement)
            path = target / f"{filename}.csv"

            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[column.name for column in columns],
                )
                writer.writeheader()
                for record in records:
                    writer.writerow({
                        column.name: csv_value(getattr(record, column.name))
                        for column in columns
                    })
                    exported += 1

    print(
        f"Exported {exported} rows to {target}. "
        "This directory contains employee and payroll data; keep it private."
    )
    return exported


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Private local directory for the CSV export",
    )
    args = parser.parse_args()

    try:
        export_live_data(args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
