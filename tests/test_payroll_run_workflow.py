
from datetime import date
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

import pytest

from app.database import SessionLocal
from app.models import PayrollItem, PayrollRun, JournalEntry

from app.services.payroll_run_service import (
    create_payroll_run,
    approve_payroll_run,
    pay_payroll_run,
    reverse_payroll_run,
)


def unique_run_id(prefix):
    return f"{prefix}-{uuid4().hex[:8]}"


def create_test_run(db, run_id):
    run = create_payroll_run(
        db,
        run_id=run_id,
        period_start=date(2026, 10, 1),
        period_end=date(2026, 10, 31),
    )

    run.status = "PROCESSED"
    run.employees_paid = 1
    run.total_gross = Decimal("30000.00")
    run.total_deductions = Decimal("3200.00")
    run.total_net = Decimal("26800.00")
    run.total_employer_contributions = Decimal("1800.00")
    run.total_employer_cost = Decimal("31800.00")

    db.add(PayrollItem(
        payroll_item_id=f"{run_id}-ITEM",
        run_id=run_id,
        employee_id="EMP-0121",
        basic=Decimal("15000.00"),
        hra=Decimal("7000.00"),
        conveyance=Decimal("2000.00"),
        medical=Decimal("1000.00"),
        special_allowance=Decimal("5000.00"),
        overtime_pay=Decimal("0.00"),
        variable_pay=Decimal("0.00"),
        gross_pay=Decimal("30000.00"),
        pf_employee=Decimal("1800.00"),
        esi_employee=Decimal("0.00"),
        pf_employer=Decimal("1800.00"),
        esi_employer=Decimal("0.00"),
        professional_tax=Decimal("200.00"),
        tds=Decimal("1200.00"),
        other_deductions=Decimal("0.00"),
        total_deductions=Decimal("3200.00"),
        net_pay=Decimal("26800.00"),
    ))

    db.flush()
    return run


def test_create_payroll_run_starts_as_draft():
    db = SessionLocal()
    try:
        run = create_payroll_run(
            db,
            unique_run_id("TEST-T12-DRAFT"),
            date(2026, 10, 1),
            date(2026, 10, 31),
        )

        assert run.status == "DRAFT"
        assert run.journal_entry_id is None

    finally:
        db.rollback()
        db.close()


def test_cannot_approve_draft_payroll_run():
    db = SessionLocal()
    try:
        run_id = unique_run_id("TEST-T12-APPROVE-DRAFT")

        create_payroll_run(
            db,
            run_id,
            date(2026, 10, 1),
            date(2026, 10, 31),
        )

        with pytest.raises(ValueError):
            approve_payroll_run(
                db,
                run_id,
                "EMP-0121",
                "TEST-IDEMPOTENCY-001",
            )

    finally:
        db.rollback()
        db.close()


def test_reject_invalid_payroll_period():
    db = SessionLocal()
    try:
        with pytest.raises(ValueError):
            create_payroll_run(
                db,
                unique_run_id("TEST-T12-INVALID"),
                date(2026, 10, 31),
                date(2026, 10, 1),
            )

    finally:
        db.rollback()
        db.close()


def test_approval_posts_balanced_journal_and_is_idempotent():
    db = SessionLocal()
    try:
        run_id = unique_run_id("TEST-T12-APPROVAL")
        create_test_run(db, run_id)

        first = approve_payroll_run(
            db, run_id, "EMP-0121", "TEST-T12-KEY-001"
        )

        entry_id = first.journal_entry_id

        assert first.status == "APPROVED"
        assert entry_id is not None

        entry = db.get(JournalEntry, entry_id)

        assert entry.status == "POSTED"
        assert entry.source_type == "PAYROLL_RUN"
        assert entry.source_id == run_id
        assert entry.total_debit == entry.total_credit

        second = approve_payroll_run(
            db, run_id, "EMP-0121", "TEST-T12-KEY-001"
        )

        assert second.journal_entry_id == entry_id

        count = db.query(JournalEntry).filter(
            JournalEntry.source_type == "PAYROLL_RUN",
            JournalEntry.source_id == run_id,
        ).count()

        assert count == 1

    finally:
        db.rollback()
        db.close()


def test_approval_rejects_different_idempotency_key():
    db = SessionLocal()
    try:
        run_id = unique_run_id("TEST-T12-KEY-REJECT")
        create_test_run(db, run_id)

        approve_payroll_run(
            db, run_id, "EMP-0121", "TEST-T12-KEY-002"
        )

        with pytest.raises(ValueError):
            approve_payroll_run(
                db, run_id, "EMP-0121", "TEST-T12-KEY-003"
            )

    finally:
        db.rollback()
        db.close()


def test_payment_is_idempotent():
    db = SessionLocal()
    try:
        run_id = unique_run_id("TEST-T12-PAYMENT")
        create_test_run(db, run_id)

        approve_payroll_run(
            db, run_id, "EMP-0121", "TEST-T12-PAY-KEY"
        )

        first = pay_payroll_run(
            db, run_id, date(2026, 11, 1), "EMP-0121"
        )

        payment_entry_id = first.payment_journal_entry_id

        assert first.status == "PAID"
        assert payment_entry_id is not None

        second = pay_payroll_run(
            db, run_id, date(2026, 11, 1), "EMP-0121"
        )

        assert second.payment_journal_entry_id == payment_entry_id

        count = db.query(JournalEntry).filter(
            JournalEntry.source_type == "PAYROLL_PAYMENT",
            JournalEntry.source_id == f"PAY-{run_id}",
        ).count()

        assert count == 1

    finally:
        db.rollback()
        db.close()


def test_paid_payroll_run_can_be_reversed():
    db = SessionLocal()
    try:
        run_id = unique_run_id("TEST-T12-REVERSAL")
        create_test_run(db, run_id)

        approve_payroll_run(
            db, run_id, "EMP-0121", "TEST-T12-REV-KEY"
        )

        pay_payroll_run(
            db, run_id, date(2026, 11, 1), "EMP-0121"
        )

        result = reverse_payroll_run(
            db, run_id, date(2026, 11, 2), "EMP-0121"
        )

        assert result.status == "REVERSED"

        reversals = db.query(JournalEntry).filter(
            JournalEntry.source_type == "REVERSAL",
            JournalEntry.source_id.in_([
                f"REV-{result.journal_entry_id}",
                f"REV-{result.payment_journal_entry_id}",
            ]),
        ).all()

        assert len(reversals) == 2
        assert all(entry.status == "POSTED" for entry in reversals)

    finally:
        db.rollback()
        db.close()


def test_approval_rolls_back_when_ledger_posting_fails():
    db = SessionLocal()
    run_id = unique_run_id("TEST-T12-POST-FAIL")

    try:
        create_test_run(db, run_id)

        # Commit setup so rollback only affects the approval transaction.
        db.commit()

        with patch(
            "app.services.payroll_run_service.post_journal_entry",
            side_effect=RuntimeError("Simulated ledger failure"),
        ):
            with pytest.raises(RuntimeError):
                approve_payroll_run(
                    db,
                    run_id,
                    "EMP-0121",
                    "TEST-T12-FAIL-KEY",
                )

        db.rollback()

        run = db.get(PayrollRun, run_id)

        assert run is not None
        assert run.status == "PROCESSED"
        assert run.journal_entry_id is None

        count = db.query(JournalEntry).filter(
            JournalEntry.source_type == "PAYROLL_RUN",
            JournalEntry.source_id == run_id,
        ).count()

        assert count == 0

        # Remove this committed test setup so repeated test runs stay clean.
        db.query(PayrollItem).filter(
            PayrollItem.run_id == run_id
        ).delete(synchronize_session=False)

        db.query(PayrollRun).filter(
            PayrollRun.run_id == run_id
        ).delete(synchronize_session=False)

        db.commit()

    finally:
        db.rollback()
        db.close()
