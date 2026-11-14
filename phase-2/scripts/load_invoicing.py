
import csv
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from app.config import settings
from app.database import SessionLocal
from app.models import Client, Invoice, InvoiceItem, InvoicePayment

DATA_DIR = Path(settings.data_dir)


def read_csv(filename):
    with open(DATA_DIR / filename, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def clean(value):
    return value.strip() if value and value.strip() else None


def dec(value, default="0"):
    return Decimal(clean(value) or default)


def load_clients(db):
    rows = read_csv("clients.csv")
    for r in rows:
        r["payment_terms_days"] = int(r["payment_terms_days"])
        r["primary_service_line"] = clean(r["primary_service_line"])
        r["industry"] = clean(r["industry"])
        r["city"] = clean(r["city"])
        r["state_or_region"] = clean(r["state_or_region"])
        r["country"] = clean(r["country"])
        r["gst_registration"] = clean(r["gst_registration"])
        r["payment_behaviour"] = clean(r["payment_behaviour"])
        r["contact_email"] = clean(r["contact_email"])
        r["onboarded_on"] = date.fromisoformat(r["onboarded_on"])
        db.merge(Client(**r))
    db.flush()
    print(f"Clients loaded: {len(rows)}")


def load_invoices(db):
    rows = read_csv("invoices.csv")
    for r in rows:
        for field in ("invoice_date", "due_date"):
            r[field] = date.fromisoformat(r[field])

        r["last_payment_date"] = (
            date.fromisoformat(r["last_payment_date"])
            if clean(r["last_payment_date"]) else None
        )
        r["created_at"] = datetime.fromisoformat(r["created_at"])

        for field in (
            "subtotal", "gst_rate_percent", "gst_amount",
            "total_amount", "amount_paid", "balance_due"
        ):
            r[field] = dec(r[field])

        for field in (
            "po_number", "created_by", "ledger_entry_id",
            "carried_in_from_prior_period"
        ):
            r[field] = clean(r[field])

        db.merge(Invoice(**r))
    db.flush()
    print(f"Invoices loaded: {len(rows)}")


def load_invoice_items(db):
    rows = read_csv("invoice_items.csv")
    for r in rows:
        r["line_no"] = int(r["line_no"])
        for field in ("quantity", "unit_price", "amount"):
            r[field] = dec(r[field])
        db.merge(InvoiceItem(**r))
    db.flush()
    print(f"Invoice items loaded: {len(rows)}")


def load_invoice_payments(db):
    rows = read_csv("invoice_payments.csv")
    for r in rows:
        r["payment_date"] = date.fromisoformat(r["payment_date"])
        r["amount"] = dec(r["amount"])
        r["reference_no"] = clean(r["reference_no"])
        r["received_by"] = clean(r["received_by"])
        r["ledger_entry_id"] = clean(r["ledger_entry_id"])
        db.merge(InvoicePayment(**r))
    db.flush()
    print(f"Invoice payments loaded: {len(rows)}")


def main():
    with SessionLocal() as db:
        try:
            load_clients(db)
            load_invoices(db)
            load_invoice_items(db)
            load_invoice_payments(db)
            db.commit()
            print("Invoicing CSV import completed successfully.")
        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    main()
