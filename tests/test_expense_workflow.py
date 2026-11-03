from decimal import Decimal
from datetime import date, datetime
import pytest

from app.database import SessionLocal
from app.services.expense_service import (
    submit_expense,
    approve_expense,
    pay_expense,
)


def create_test_expense(db, expense_id, submitted_by="EMP-0148"):
    return submit_expense(
        db,
        expense_id=expense_id,
        expense_date=date(2026, 10, 1),
        vendor_id="V-002",
        bill_reference=f"TEST-{expense_id}",
        description="Workflow test expense",
        category_account="5101",
        amount_excl_gst=Decimal("1000"),
        gst_rate_percent=Decimal("18"),
        gst_amount=Decimal("180"),
        due_date=date(2026, 10, 31),
        submitted_by=submitted_by,
    )


def test_cannot_pay_before_approval():
    db = SessionLocal()
    try:
        expense_id = "TEST-PAY-BEFORE-APPROVAL"
        create_test_expense(db, expense_id)

        with pytest.raises(ValueError):
            pay_expense(
                db,
                expense_id,
                payment_date=date(2026, 10, 10),
                payment_mode="NEFT",
                paid_by="USR-HARSENTH",
            )
    finally:
        db.rollback()
        db.close()


def test_creator_cannot_approve_own_expense():
    db = SessionLocal()
    try:
        expense_id = "TEST-SELF-APPROVAL"
        create_test_expense(db, expense_id, submitted_by="EMP-0148")

        with pytest.raises(ValueError):
            approve_expense(
                db,
                expense_id,
                approved_by="EMP-0148",
            )
    finally:
        db.rollback()
        db.close()


def test_approved_expense_can_be_paid():
    db = SessionLocal()
    try:
        expense_id = f"TEST-APPROVE-AND-PAY-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        create_test_expense(db, expense_id)

        approve_expense(
            db,
            expense_id,
            approved_by="EMP-0121",
        )

        result = pay_expense(
            db,
            expense_id,
            payment_date=date(2026, 10, 10),
            payment_mode="NEFT",
            paid_by="USR-HARSENTH",
        )

        assert result.status == "PAID"
        assert result.payment_ledger_entry_id is not None

        db.commit()
    finally:
        db.rollback()
        db.close()