
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.database import SessionLocal
from app.models import ChartOfAccount, JournalEntry, JournalLine
from app.services.accounting_service import (
    create_journal_entry,
    post_journal_entry,
    reverse_journal_entry,
    account_balance,
)


def setup_accounts(db):
    suffix = uuid4().hex[:6].upper()
    expense = f"E{suffix}"
    payable = f"L{suffix}"

    db.add_all([
        ChartOfAccount(
            account_code=expense,
            account_name="Test Expense",
            account_type="EXPENSE",
            normal_balance="DEBIT",
            is_group="N",
            statement="Income Statement",
            is_active="Y",
        ),
        ChartOfAccount(
            account_code=payable,
            account_name="Test Payable",
            account_type="LIABILITY",
            normal_balance="CREDIT",
            is_group="N",
            statement="Balance Sheet",
            is_active="Y",
        ),
    ])
    db.commit()
    return expense, payable


def create_test_entry(db, expense, payable, source_id):
    return create_journal_entry(
        db,
        entry_date=date(2025, 4, 30),
        posting_period="2025-04",
        financial_year="2025-26",
        description="Accounting test",
        source_type="TEST",
        source_id=source_id,
        lines=[
            {"account_code": expense, "debit": "100", "credit": "0"},
            {"account_code": payable, "debit": "0", "credit": "100"},
        ],
    )


def test_unbalanced_entry_is_rejected():
    with SessionLocal() as db:
        expense, payable = setup_accounts(db)

        with pytest.raises(ValueError, match="Unbalanced"):
            create_journal_entry(
                db,
                entry_date=date(2025, 4, 30),
                posting_period="2025-04",
                financial_year="2025-26",
                description="Unbalanced test",
                source_type="TEST",
                source_id=uuid4().hex,
                lines=[
                    {"account_code": expense, "debit": "100", "credit": "0"},
                    {"account_code": payable, "debit": "0", "credit": "90"},
                ],
            )


def test_balanced_entry_can_be_created_and_posted():
    with SessionLocal() as db:
        expense, payable = setup_accounts(db)
        entry = create_test_entry(db, expense, payable, uuid4().hex)

        assert entry.status == "DRAFT"

        post_journal_entry(db, entry.entry_id)
        db.commit()

        assert db.get(JournalEntry, entry.entry_id).status == "POSTED"


def test_posted_entry_can_be_reversed():
    with SessionLocal() as db:
        expense, payable = setup_accounts(db)
        entry = create_test_entry(db, expense, payable, uuid4().hex)

        post_journal_entry(db, entry.entry_id)
        db.commit()

        reversal = reverse_journal_entry(
            db,
            entry.entry_id,
            reversal_date=date(2025, 5, 1),
        )
        db.commit()

        assert reversal.status == "POSTED"
        assert reversal.total_debit == Decimal("100.00")
        assert reversal.total_credit == Decimal("100.00")
        assert reversal.reversal_of_source_id == entry.source_id


def test_account_balance_uses_posted_entries():
    with SessionLocal() as db:
        expense, payable = setup_accounts(db)
        entry = create_test_entry(db, expense, payable, uuid4().hex)

        post_journal_entry(db, entry.entry_id)
        db.commit()

        balance = account_balance(
            db, expense, date(2025, 4, 30)
        )

        assert balance == Decimal("100.00")

def create_posted_test_entry(db):
    expense, payable = setup_accounts(db)
    entry = create_test_entry(db, expense, payable, uuid4().hex)
    post_journal_entry(db, entry.entry_id)
    db.commit()
    return entry


def test_posted_entry_cannot_be_edited():
    with SessionLocal() as db:
        entry = create_posted_test_entry(db)

        entry.description = "Modified posted entry"

        with pytest.raises(ValueError, match="cannot be modified"):
            db.flush()

        db.rollback()


def test_posted_entry_cannot_be_deleted():
    with SessionLocal() as db:
        entry = create_posted_test_entry(db)

        db.delete(entry)

        with pytest.raises(ValueError, match="cannot be deleted"):
            db.flush()

        db.rollback()


def test_posted_journal_line_cannot_be_edited():
    with SessionLocal() as db:
        entry = create_posted_test_entry(db)
        line = db.query(JournalLine).filter_by(
            entry_id=entry.entry_id
        ).first()

        line.line_description = "Modified posted line"

        with pytest.raises(ValueError, match="cannot be modified"):
            db.flush()

        db.rollback()


def test_posted_journal_line_cannot_be_deleted():
    with SessionLocal() as db:
        entry = create_posted_test_entry(db)
        line = db.query(JournalLine).filter_by(
            entry_id=entry.entry_id
        ).first()

        db.delete(line)

        with pytest.raises(ValueError, match="cannot be modified"):
            db.flush()

        db.rollback()
