
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models import ChartOfAccount, JournalEntry, JournalLine
from app.services import accounting_service as service


def fake_account(code="1000", normal_balance="DEBIT", active="Y"):
    return SimpleNamespace(
        account_code=code,
        is_active=active,
        normal_balance=normal_balance,
    )


def fake_db():
    return MagicMock()


def fake_entry(status="DRAFT", source_id="SRC-1"):
    return SimpleNamespace(
        entry_id="JE-TEST",
        status=status,
        source_id=source_id,
        financial_year="2026-27",
        total_debit=Decimal("100.00"),
        total_credit=Decimal("100.00"),
    )


# MONEY

def test_money_rounds_half_up():
    assert service.money("10.125") == Decimal("10.13")
    assert service.money("10.124") == Decimal("10.12")


# CREATE JOURNAL ENTRY

def test_create_journal_entry_rejects_empty_lines():
    db = fake_db()

    with pytest.raises(ValueError, match="at least one line"):
        service.create_journal_entry(
            db,
            entry_date=date(2026, 10, 1),
            posting_period="2026-10",
            financial_year="2026-27",
            description="Test",
            source_type="TEST",
            source_id="SRC-1",
            lines=[],
        )


def test_create_journal_entry_rejects_negative_amount():
    db = fake_db()
    db.get.return_value = fake_account()

    with pytest.raises(ValueError, match="cannot be negative"):
        service.create_journal_entry(
            db,
            entry_date=date(2026, 10, 1),
            posting_period="2026-10",
            financial_year="2026-27",
            description="Test",
            source_type="TEST",
            source_id="SRC-1",
            lines=[
                {"account_code": "1000", "debit": -10, "credit": 0}
            ],
        )


@pytest.mark.parametrize(
    "debit,credit",
    [
        (100, 100),
        (0, 0),
    ],
)
def test_create_journal_entry_rejects_invalid_line(debit, credit):
    db = fake_db()

    with pytest.raises(ValueError, match="either a debit or a credit"):
        service.create_journal_entry(
            db,
            entry_date=date(2026, 10, 1),
            posting_period="2026-10",
            financial_year="2026-27",
            description="Test",
            source_type="TEST",
            source_id="SRC-1",
            lines=[
                {
                    "account_code": "1000",
                    "debit": debit,
                    "credit": credit,
                }
            ],
        )


@pytest.mark.parametrize(
    "account",
    [
        None,
        fake_account(active="N"),
    ],
)
def test_create_journal_entry_rejects_invalid_account(account):
    db = fake_db()
    db.get.return_value = account

    with pytest.raises(ValueError, match="Invalid or inactive account"):
        service.create_journal_entry(
            db,
            entry_date=date(2026, 10, 1),
            posting_period="2026-10",
            financial_year="2026-27",
            description="Test",
            source_type="TEST",
            source_id="SRC-1",
            lines=[
                {"account_code": "1000", "debit": 100, "credit": 0}
            ],
        )


def test_create_journal_entry_rejects_unbalanced_amounts():
    db = fake_db()
    db.get.return_value = fake_account()

    with pytest.raises(ValueError, match="Unbalanced journal entry"):
        service.create_journal_entry(
            db,
            entry_date=date(2026, 10, 1),
            posting_period="2026-10",
            financial_year="2026-27",
            description="Test",
            source_type="TEST",
            source_id="SRC-1",
            lines=[
                {"account_code": "1000", "debit": 100, "credit": 0}
            ],
        )


def test_create_journal_entry_success():
    db = fake_db()
    db.get.return_value = fake_account()

    entry = service.create_journal_entry(
        db,
        entry_date=date(2026, 10, 1),
        posting_period="2026-10",
        financial_year="2026-27",
        description="Test entry",
        source_type="TEST",
        source_id="SRC-1",
        created_by="tester",
        lines=[
            {
                "account_code": "1000",
                "debit": 100,
                "credit": 0,
                "line_description": "Debit line",
            },
            {
                "account_code": "2000",
                "debit": 0,
                "credit": 100,
                "line_description": "Credit line",
            },
        ],
    )

    assert entry.status == "DRAFT"
    assert entry.total_debit == Decimal("100.00")
    assert entry.total_credit == Decimal("100.00")
    assert db.add.call_count == 3
    assert db.flush.call_count == 2


# POST JOURNAL ENTRY

def test_post_journal_entry_missing():
    db = fake_db()
    db.get.return_value = None

    with pytest.raises(ValueError, match="not found"):
        service.post_journal_entry(db, "MISSING")


def test_post_journal_entry_rejects_non_draft():
    db = fake_db()
    db.get.return_value = fake_entry(status="POSTED")

    with pytest.raises(ValueError, match="Only DRAFT"):
        service.post_journal_entry(db, "JE-TEST")


@pytest.mark.parametrize(
    "lines",
    [
        [],
        [
            SimpleNamespace(
                debit=Decimal("100"),
                credit=Decimal("0"),
            ),
            SimpleNamespace(
                debit=Decimal("0"),
                credit=Decimal("50"),
            ),
        ],
    ],
)
def test_post_journal_entry_rejects_empty_or_unbalanced(lines):
    db = fake_db()
    db.get.return_value = fake_entry()
    db.query.return_value.filter_by.return_value.all.return_value = lines

    with pytest.raises(ValueError, match="empty or unbalanced"):
        service.post_journal_entry(db, "JE-TEST")


def test_post_journal_entry_success():
    db = fake_db()
    entry = fake_entry()
    db.get.return_value = entry
    db.query.return_value.filter_by.return_value.all.return_value = [
        SimpleNamespace(debit=100, credit=0),
        SimpleNamespace(debit=0, credit=100),
    ]

    result = service.post_journal_entry(db, "JE-TEST")

    assert result.status == "POSTED"
    assert result.total_debit == Decimal("100.00")
    assert result.total_credit == Decimal("100.00")


# REVERSE JOURNAL ENTRY

def test_reverse_journal_entry_missing():
    db = fake_db()
    db.get.return_value = None

    with pytest.raises(ValueError, match="not found"):
        service.reverse_journal_entry(
            db, "MISSING", reversal_date=date(2026, 10, 31)
        )


def test_reverse_journal_entry_rejects_non_posted():
    db = fake_db()
    db.get.return_value = fake_entry(status="DRAFT")

    with pytest.raises(ValueError, match="Only POSTED"):
        service.reverse_journal_entry(
            db, "JE-TEST", reversal_date=date(2026, 10, 31)
        )


def test_reverse_journal_entry_rejects_duplicate():
    db = fake_db()
    db.get.return_value = fake_entry(status="POSTED")
    db.query.return_value.filter_by.return_value.first.return_value = object()

    with pytest.raises(ValueError, match="already been reversed"):
        service.reverse_journal_entry(
            db, "JE-TEST", reversal_date=date(2026, 10, 31)
        )


def test_reverse_journal_entry_success():
    db = fake_db()
    original = fake_entry(status="POSTED")

    db.get.return_value = original
    db.query.return_value.filter_by.return_value.first.return_value = None
    db.query.return_value.filter_by.return_value.order_by.return_value.all.return_value = [
        SimpleNamespace(
            account_code="1000",
            debit=Decimal("100"),
            credit=Decimal("0"),
            cost_center_department_id=None,
            line_description="Original debit",
        ),
        SimpleNamespace(
            account_code="2000",
            debit=Decimal("0"),
            credit=Decimal("100"),
            cost_center_department_id=None,
            line_description="Original credit",
        ),
    ]

    reversal = fake_entry(status="POSTED", source_id="REV-JE-TEST")

    with (
        patch.object(service, "create_journal_entry", return_value=reversal) as create,
        patch.object(service, "post_journal_entry") as post,
    ):
        result = service.reverse_journal_entry(
            db,
            "JE-TEST",
            reversal_date=date(2026, 10, 31),
            created_by="tester",
        )

    assert result.reversal_of_source_id == original.source_id
    create.assert_called_once()
    post.assert_called_once_with(db, reversal.entry_id)


# ACCOUNT BALANCE

def test_account_balance_missing_account():
    db = fake_db()
    db.get.return_value = None

    with pytest.raises(ValueError, match="Account not found"):
        service.account_balance(
            db, "9999", date(2026, 10, 31)
        )


def test_account_balance_debit_normal():
    db = fake_db()
    db.get.return_value = fake_account(normal_balance="DEBIT")

    entry = SimpleNamespace(entry_id="JE-1")
    db.query.return_value.join.return_value.filter.return_value.all.return_value = [
        entry
    ]
    db.query.return_value.filter_by.return_value.all.return_value = [
        SimpleNamespace(debit=100, credit=20)
    ]

    result = service.account_balance(
        db, "1000", date(2026, 10, 31)
    )

    assert result == Decimal("80.00")


def test_account_balance_credit_normal():
    db = fake_db()
    db.get.return_value = fake_account(normal_balance="CREDIT")

    entry = SimpleNamespace(entry_id="JE-1")
    db.query.return_value.join.return_value.filter.return_value.all.return_value = [
        entry
    ]
    db.query.return_value.filter_by.return_value.all.return_value = [
        SimpleNamespace(debit=20, credit=100)
    ]

    result = service.account_balance(
        db, "2000", date(2026, 10, 31)
    )

    assert result == Decimal("80.00")


# TRIAL BALANCE

def test_trial_balance_returns_formatted_rows():
    db = fake_db()
    db.query.return_value.join.return_value.join.return_value.filter.return_value.group_by.return_value.order_by.return_value.all.return_value = [
        SimpleNamespace(
            account_code="1000",
            account_name="Cash",
            debit=100,
            credit=0,
        )
    ]

    result = service.trial_balance(
        db, date(2026, 10, 1), date(2026, 10, 31)
    )

    assert result[0]["account_code"] == "1000"
    assert result[0]["debit"] == Decimal("100.00")


# PROFIT AND LOSS

def test_profit_and_loss_calculates_profit():
    db = fake_db()
    db.query.return_value.join.return_value.join.return_value.filter.return_value.group_by.return_value.order_by.return_value.all.return_value = [
        SimpleNamespace(
            account_code="4000",
            account_name="Sales",
            account_type="INCOME",
            debit=0,
            credit=1000,
        ),
        SimpleNamespace(
            account_code="5000",
            account_name="Rent",
            account_type="EXPENSE",
            debit=300,
            credit=0,
        ),
    ]

    result = service.profit_and_loss(
        db, date(2026, 10, 1), date(2026, 10, 31)
    )

    assert result["revenue"] == Decimal("1000.00")
    assert result["expenses"] == Decimal("300.00")
    assert result["profit"] == Decimal("700.00")


# BALANCE SHEET

def test_balance_sheet_calculates_balances():
    db = fake_db()

    db.query.return_value.join.return_value.join.return_value.filter.return_value.group_by.return_value.order_by.return_value.all.return_value = [
        SimpleNamespace(
            account_code="1000",
            account_name="Cash",
            account_type="ASSET",
            normal_balance="DEBIT",
            debit=1000,
            credit=0,
        ),
        SimpleNamespace(
            account_code="2000",
            account_name="Payables",
            account_type="LIABILITY",
            normal_balance="CREDIT",
            debit=0,
            credit=200,
        ),
        SimpleNamespace(
            account_code="3000",
            account_name="Capital",
            account_type="EQUITY",
            normal_balance="CREDIT",
            debit=0,
            credit=300,
        ),
    ]

    pnl_result = {
        "accounts": [],
        "revenue": Decimal("0.00"),
        "expenses": Decimal("0.00"),
        "profit": Decimal("500.00"),
    }

    with patch.object(
        service, "profit_and_loss", return_value=pnl_result
    ):
        result = service.balance_sheet(
            db,
            as_of_date=date(2026, 10, 31),
            financial_year_start=date(2026, 4, 1),
        )

    assert result["assets"] == Decimal("1000.00")
    assert result["liabilities"] == Decimal("200.00")
    assert result["equity"] == Decimal("300.00")
    assert result["current_profit"] == Decimal("500.00")
    assert result["balanced"] is True
    assert result["difference"] == Decimal("0.00")
