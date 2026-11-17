
import argparse
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.database import SessionLocal
from app.models import PayrollRun, PayrollItem


SOURCE = Path("03_Data/csv/payroll_items.csv")

CORE_MONEY_FIELDS = (
    "basic",
    "hra",
    "conveyance",
    "medical",
    "special_allowance",
    "overtime_pay",
    "variable_pay",
    "gross_pay",
    "pf_employee",
    "esi_employee",
    "professional_tax",
    "tds",
    "other_deductions",
    "total_deductions",
    "net_pay",
)

ADDITIONAL_MONEY_FIELDS = (
    "pf_employer",
    "esi_employer",
    "employer_cost",
)

OPTIONAL_DECIMAL_FIELDS = (
    "calendar_days",
    "days_employed",
    "lop_days",
    "payable_days",
    "monthly_fixed_gross",
    "earned_fixed_pay",
    "overtime_hours_paid",
)

OPTIONAL_TEXT_FIELDS = (
    "department_id",
    "role_id",
    "variable_pay_type",
    "calculation_note",
)


def parse_money(value):
    return Decimal(value or "0").quantize(Decimal("0.01"))


def parse_optional_decimal(value):
    if value is None or value.strip() == "":
        return None
    return Decimal(value).quantize(Decimal("0.01"))


def parse_optional_date(value):
    return date.fromisoformat(value) if value else None


def assign_missing(item, field, expected):
    """Fill NULL/zero placeholders; reject conflicting existing values."""
    current = getattr(item, field)

    if current == expected:
        return False

    if current is None or current == "":
        if expected is None:
            return False
        setattr(item, field, expected)
        return True

    if (
        isinstance(current, (int, Decimal))
        and not isinstance(current, bool)
        and current == 0
        and isinstance(expected, (int, Decimal))
        and not isinstance(expected, bool)
    ):
        if expected != 0:
            setattr(item, field, expected)
            return True

    raise ValueError(
        f"Conflict in payroll item {item.payroll_item_id}.{field}: "
        f"database={current!r}, CSV={expected!r}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Safely enrich historical payroll item metadata."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit changes. Without this, the importer runs in dry-run mode.",
    )
    args = parser.parse_args()

    if not SOURCE.is_file():
        raise FileNotFoundError(f"Payroll source not found: {SOURCE}")

    with SOURCE.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError("Payroll items CSV is empty.")

    item_ids = [row["payroll_item_id"].strip() for row in rows]
    if len(item_ids) != len(set(item_ids)):
        raise ValueError("Duplicate payroll item IDs found in CSV.")

    db = SessionLocal()

    try:
        existing_items = {
            item.payroll_item_id: item
            for item in db.query(PayrollItem).all()
        }

        existing_runs = {
            run.run_id: run
            for run in db.query(PayrollRun).all()
        }

        missing_items = sorted(set(item_ids) - set(existing_items))
        if missing_items:
            raise ValueError(
                "Official payroll items missing from database. "
                f"Import aborted: {missing_items[:20]}"
            )

        changes = 0

        for row in rows:
            item_id = row["payroll_item_id"].strip()
            item = existing_items[item_id]

            run_id = row["run_id"].strip()
            run = existing_runs.get(run_id)

            if run is None:
                raise ValueError(
                    f"{item_id}: payroll run {run_id} does not exist."
                )

            if item.run_id != run_id:
                raise ValueError(
                    f"{item_id}: run ID conflict. "
                    f"DB={item.run_id!r}, CSV={run_id!r}"
                )

            if item.employee_id != row["employee_id"].strip():
                raise ValueError(
                    f"{item_id}: employee ID conflict. "
                    f"DB={item.employee_id!r}, "
                    f"CSV={row['employee_id']!r}"
                )

            # Never recalculate or overwrite existing employee pay values.
            for field in CORE_MONEY_FIELDS:
                expected = parse_money(row[field])
                current = getattr(item, field)

                if current is None or Decimal(str(current)).quantize(
                    Decimal("0.01")
                ) != expected:
                    raise ValueError(
                        f"{item_id}: financial value conflict in {field}. "
                        f"DB={current!r}, CSV={expected!r}. "
                        "No financial values were changed."
                    )

            # Restore missing employer contributions and employer cost.
            for field in ADDITIONAL_MONEY_FIELDS:
                expected = parse_money(row[field])
                if assign_missing(item, field, expected):
                    changes += 1

            # Restore period dates.
            for field in ("period_start", "period_end"):
                expected = parse_optional_date(row[field])
                if assign_missing(item, field, expected):
                    changes += 1

            # Restore optional attendance and salary metadata.
            for field in OPTIONAL_DECIMAL_FIELDS:
                expected = parse_optional_decimal(row[field])
                if assign_missing(item, field, expected):
                    changes += 1

            for field in OPTIONAL_TEXT_FIELDS:
                expected = row[field].strip() or None
                if assign_missing(item, field, expected):
                    changes += 1

        db.flush()

        print("Official payroll items checked:", len(rows))
        print("Existing database payroll items:", len(existing_items))
        print("Fields ready to populate:", changes)
        print("Mode:", "APPLY" if args.apply else "DRY RUN")

        if args.apply:
            db.commit()
            print("Payroll item history successfully reconciled.")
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
