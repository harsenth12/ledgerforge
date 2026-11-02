import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.config import settings
from app.database import SessionLocal
from app.models import Vendor, ExpenseBill

DATA_DIR = Path(settings.data_dir)


def read_csv(filename):
    with open(DATA_DIR / filename, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def clean(value):
    return value.strip() if value and value.strip() else None


def dec(value, default="0"):
    return Decimal(clean(value) or default)


def load_vendors(db):
    rows = read_csv("vendors.csv")

    for r in rows:
        r["primary_expense_account"] = clean(r["primary_expense_account"])
        r["payment_terms_days"] = int(r["payment_terms_days"])
        r["city"] = clean(r["city"])
        r["gst_registration"] = clean(r["gst_registration"])
        r["is_active"] = clean(r["is_active"]).upper() == "Y"

        db.merge(Vendor(**r))

    db.flush()
    print(f"Vendors loaded: {len(rows)}")


def load_expenses(db):
    rows = read_csv("expenses.csv")

    for r in rows:
        for field in ("expense_date", "due_date"):
            r[field] = date.fromisoformat(r[field])

        r["paid_date"] = (
            date.fromisoformat(r["paid_date"])
            if clean(r["paid_date"]) else None
        )

        for field in (
            "amount_excl_gst",
            "gst_rate_percent",
            "gst_amount",
            "total_amount",
        ):
            r[field] = dec(r[field])

        for field in (
            "category_account",
            "vendor_id",
            "bill_reference",
            "description",
            "department_id",
            "payment_mode",
            "submitted_by",
            "approved_by",
            "ledger_entry_id",
            "payment_ledger_entry_id",
        ):
            r[field] = clean(r[field])

        db.merge(ExpenseBill(**r))

    db.flush()
    print(f"Expense bills loaded: {len(rows)}")


def main():
    db = SessionLocal()

    try:
        load_vendors(db)
        load_expenses(db)
        db.commit()
        print("Vendor and expense data loaded successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
