
import argparse
import csv
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from app.database import SessionLocal
from app.models import PayrollRun, JournalEntry


SOURCE = Path("03_Data/csv/payroll_runs.csv")

MONEY_FIELDS = (
    "total_gross",
    "total_deductions",
    "total_net",
    "total_employer_contributions",
    "total_employer_cost",
)


def parse_date(value):
    return date.fromisoformat(value) if value else None


def parse_datetime(value):
    return datetime.fromisoformat(value) if value else None


def parse_money(value):
    return Decimal(value or "0").quantize(Decimal("0.01"))



def assign_missing(obj, field, expected):
    """Fill NULL or zero placeholders; reject conflicting nonzero values."""
    current = getattr(obj, field)

    if current == expected:
        return False

    if current is None or current == "":
        setattr(obj, field, expected)
        return True

    # Numeric zero is treated as an unpopulated placeholder.
    if (
        isinstance(current, (int, Decimal))
        and not isinstance(current, bool)
        and current == 0
        and isinstance(expected, (int, Decimal))
        and not isinstance(expected, bool)
    ):
        if expected != 0:
            setattr(obj, field, expected)
            return True

    raise ValueError(
        f"Conflict in {obj.run_id}.{field}: "
        f"database={current!r}, CSV={expected!r}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Safely reconcile historical payroll run metadata."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit validated changes. Without this, runs in dry-run mode.",
    )
    args = parser.parse_args()

    if not SOURCE.is_file():
        raise FileNotFoundError(f"Payroll source not found: {SOURCE}")

    with SOURCE.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError("Payroll runs CSV is empty.")

    run_ids = [row["run_id"].strip() for row in rows]
    if len(run_ids) != len(set(run_ids)):
        raise ValueError("Duplicate run IDs found in payroll_runs.csv.")

    db = SessionLocal()

    try:
        existing_runs = {
            run.run_id: run for run in db.query(PayrollRun).all()
        }

        missing = sorted(set(run_ids) - set(existing_runs))
        if missing:
            raise ValueError(
                "CSV payroll runs missing from database. "
                f"Import aborted: {missing}"
            )

        changes = 0

        for row in rows:
            run_id = row["run_id"].strip()
            run = existing_runs[run_id]

            # Existing identity and payroll lifecycle fields are immutable.
            if run.period_start != parse_date(row["period_start"]):
                raise ValueError(f"{run_id}: period_start conflict.")

            if run.period_end != parse_date(row["period_end"]):
                raise ValueError(f"{run_id}: period_end conflict.")

            if run.status != row["status"].strip():
                raise ValueError(
                    f"{run_id}: status conflict. "
                    f"DB={run.status!r}, CSV={row['status']!r}"
                )

            expected = {
                "pay_date": parse_date(row["pay_date"]),
                "employees_paid": int(row["employees_paid"] or 0),
                "total_gross": parse_money(row["total_gross"]),
                "total_deductions": parse_money(row["total_deductions"]),
                "total_net": parse_money(row["total_net"]),
                "total_employer_contributions": parse_money(
                    row["total_employer_contributions"]
                ),
                "total_employer_cost": parse_money(
                    row["total_employer_cost"]
                ),
                "run_by": row["run_by"].strip() or None,
                "approved_by": row["approved_by"].strip() or None,
                "approved_at": parse_datetime(row["approved_at"]),
                "idempotency_key": row["idempotency_key"].strip() or None,
                "journal_entry_id": row["journal_entry_id"].strip() or None,
                "calculation_version": (
                    row["calculation_version"].strip() or None
                ),
            }

            for field, value in expected.items():
                if field == "journal_entry_id" and value:
                    if db.get(JournalEntry, value) is None:
                        raise ValueError(
                            f"{run_id}: journal entry {value} does not exist."
                        )

                if assign_missing(run, field, value):
                    changes += 1

            # Do not change the existing created_at timestamp.
            source_created = parse_datetime(row["created_at"])
            if run.created_at != source_created:
                raise ValueError(
                    f"{run_id}: created_at differs from source CSV. "
                    "Manual review required."
                )

        db.flush()

        print("Payroll run records checked:", len(rows))
        print("Fields ready to populate:", changes)
        print("Existing payroll runs:", len(existing_runs))
        print("Mode:", "APPLY" if args.apply else "DRY RUN")

        if args.apply:
            db.commit()
            print("Payroll run history successfully reconciled.")
        else:
            db.rollback()
            print("Dry run complete. No database changes committed.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
