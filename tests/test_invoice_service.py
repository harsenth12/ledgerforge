from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.database import SessionLocal
from app.models import (
    Client,
    Invoice,
    InvoiceItem,
    InvoicePayment,
    JournalEntry,
    JournalLine,
)
from app.services.invoice_service import (
    send_invoice,
    record_payment,
    cancel_invoice,
    receivables_list,
)


def create_test_invoice(db, status="DRAFT"):
    suffix = uuid4().hex[:8]

    client = Client(
        client_id=f"TC{suffix}",
        client_name=f"Test Client {suffix}",
        client_type="BUSINESS",
        payment_terms_days=30,
        is_active="Y",
        primary_service_line="4001",
    )
    db.add(client)

    invoice = Invoice(
        invoice_id=f"TI{suffix}",
        invoice_number=f"TEST-{suffix}",
        client_id=client.client_id,
        invoice_date=date(2026, 10, 1),
        due_date=date(2026, 11, 30),
        created_at=datetime.now(),
        service_line_account="4001",
        currency="INR",
        subtotal=Decimal("1000.00"),
        gst_rate_percent=Decimal("18.00"),
        gst_amount=Decimal("180.00"),
        total_amount=Decimal("1180.00"),
        amount_paid=Decimal("0.00"),
        balance_due=Decimal("1180.00"),
        status=status,
    )
    db.add(invoice)

    item = InvoiceItem(
        invoice_item_id=f"IT{suffix}",
        invoice_id=invoice.invoice_id,
        line_no=1,
        description="Software service",
        quantity=Decimal("1"),
        unit_price=Decimal("1000.00"),
        amount=Decimal("1000.00"),
        revenue_account="4001",
    )
    db.add(item)
    db.flush()

    return invoice


def test_draft_invoice_does_not_post():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)

        assert invoice.status == "DRAFT"
        assert invoice.ledger_entry_id is None

        cancel_invoice(db, invoice.invoice_id)
        db.commit()

        assert invoice.status == "CANCELLED"
        assert invoice.ledger_entry_id is None


def test_sending_invoice_posts_balanced_entry():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)

        send_invoice(db, invoice.invoice_id)
        db.commit()

        entry = db.get(JournalEntry, invoice.ledger_entry_id)

        assert invoice.status == "SENT"
        assert entry.status == "POSTED"
        assert entry.total_debit == Decimal("1180.00")
        assert entry.total_credit == Decimal("1180.00")


def test_payment_updates_invoice_balance_and_status():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)
        send_invoice(db, invoice.invoice_id)

        payment = record_payment(
            db,
            invoice.invoice_id,
            payment_id=f"PAY-{uuid4().hex[:8]}",
            payment_date=date(2026, 10, 15),
            amount=Decimal("500.00"),
            payment_mode="BANK_TRANSFER",
        )
        db.commit()

        assert payment.amount == Decimal("500.00")
        assert invoice.amount_paid == Decimal("500.00")
        assert invoice.balance_due == Decimal("680.00")
        assert invoice.status == "PARTIALLY_PAID"


def test_full_payment_marks_invoice_paid():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)
        send_invoice(db, invoice.invoice_id)

        record_payment(
            db,
            invoice.invoice_id,
            payment_id=f"PAY-{uuid4().hex[:8]}",
            payment_date=date(2026, 10, 15),
            amount=Decimal("1180.00"),
            payment_mode="BANK_TRANSFER",
        )
        db.commit()

        assert invoice.balance_due == Decimal("0.00")
        assert invoice.status == "PAID"


def test_overpayment_is_rejected():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)
        send_invoice(db, invoice.invoice_id)

        with pytest.raises(ValueError, match="cannot exceed balance due"):
            record_payment(
                db,
                invoice.invoice_id,
                payment_id=f"PAY-{uuid4().hex[:8]}",
                payment_date=date(2026, 10, 15),
                amount=Decimal("1500.00"),
                payment_mode="BANK_TRANSFER",
            )

        db.rollback()


def test_sent_invoice_cancellation_creates_reversal():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)
        send_invoice(db, invoice.invoice_id)
        db.commit()

        original_id = invoice.ledger_entry_id
        cancel_invoice(db, invoice.invoice_id)
        db.commit()

        original = db.get(JournalEntry, original_id)

        reversal = (
            db.query(JournalEntry)
            .filter(
                JournalEntry.reversal_of_source_id == original.source_id,
                JournalEntry.entry_id != original.entry_id,
            )
            .first()
        )

        assert invoice.status == "CANCELLED"
        assert original.status == "POSTED"
        assert reversal is not None
        assert reversal.status == "POSTED"


def test_cancelled_invoice_is_not_in_receivables():
    with SessionLocal() as db:
        invoice = create_test_invoice(db)
        cancel_invoice(db, invoice.invoice_id)
        db.commit()

        receivables = receivables_list(db)

        assert all(
            row["client_id"] != invoice.client_id
            for row in receivables
        )