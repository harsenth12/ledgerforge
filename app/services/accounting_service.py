from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import ChartOfAccount, JournalEntry, JournalLine


CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def create_journal_entry(
    db: Session,
    *,
    entry_date: date,
    posting_period: str,
    financial_year: str,
    description: str,
    source_type: str,
    source_id: str,
    lines: list[dict],
    created_by: str | None = None,
) -> JournalEntry:
    if not lines:
        raise ValueError("Journal entry must contain at least one line.")

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    prepared_lines = []

    for line in lines:
        debit = money(line.get("debit", 0))
        credit = money(line.get("credit", 0))

        if debit < 0 or credit < 0:
            raise ValueError("Debit and credit amounts cannot be negative.")

        if (debit > 0 and credit > 0) or (debit == 0 and credit == 0):
            raise ValueError("Each line must contain either a debit or a credit.")

        account_code = line["account_code"]
        account = db.get(ChartOfAccount, account_code)

        if account is None or account.is_active != "Y":
            raise ValueError(f"Invalid or inactive account: {account_code}")

        total_debit += debit
        total_credit += credit
        prepared_lines.append((line, debit, credit))

    if total_debit != total_credit:
        raise ValueError(
            f"Unbalanced journal entry: debit={total_debit}, "
            f"credit={total_credit}."
        )

    entry_id = f"JE-{uuid4().hex[:12].upper()}"

    entry = JournalEntry(
        entry_id=entry_id,
        entry_date=entry_date,
        posting_period=posting_period,
        financial_year=financial_year,
        description=description,
        source_type=source_type,
        source_id=source_id,
        status="DRAFT",
        total_debit=total_debit,
        total_credit=total_credit,
        reversal_of_source_id=None,
        created_by=created_by,
        created_at=datetime.utcnow(),
    )

    db.add(entry)
    db.flush()

    for index, (line, debit, credit) in enumerate(prepared_lines, start=1):
        db.add(
            JournalLine(
                line_id=f"JL-{uuid4().hex[:12].upper()}",
                entry_id=entry_id,
                line_no=index,
                account_code=line["account_code"],
                debit=debit,
                credit=credit,
                cost_center_department_id=line.get(
                    "cost_center_department_id"
                ),
                line_description=line.get("line_description"),
            )
        )

    db.flush()
    return entry


def post_journal_entry(db: Session, entry_id: str) -> JournalEntry:
    entry = db.get(JournalEntry, entry_id)

    if entry is None:
        raise ValueError(f"Journal entry not found: {entry_id}")

    if entry.status != "DRAFT":
        raise ValueError("Only DRAFT journal entries can be posted.")

    lines = db.query(JournalLine).filter_by(entry_id=entry_id).all()

    debit = sum((money(line.debit) for line in lines), Decimal("0.00"))
    credit = sum((money(line.credit) for line in lines), Decimal("0.00"))

    if not lines or debit != credit:
        raise ValueError("Cannot post an empty or unbalanced journal entry.")

    entry.total_debit = debit
    entry.total_credit = credit
    entry.status = "POSTED"

    db.flush()
    return entry


def reverse_journal_entry(
    db: Session,
    entry_id: str,
    *,
    reversal_date: date,
    created_by: str | None = None,
) -> JournalEntry:
    original = db.get(JournalEntry, entry_id)

    if original is None:
        raise ValueError(f"Journal entry not found: {entry_id}")

    if original.status != "POSTED":
        raise ValueError("Only POSTED entries can be reversed.")

    existing = (
        db.query(JournalEntry)
        .filter_by(
            source_type="REVERSAL",
            source_id=f"REV-{original.entry_id}",
        )
        .first()
    )

    if existing:
        raise ValueError("This journal entry has already been reversed.")

    original_lines = (
        db.query(JournalLine)
        .filter_by(entry_id=entry_id)
        .order_by(JournalLine.line_no)
        .all()
    )

    reversal_lines = [
        {
            "account_code": line.account_code,
            "debit": line.credit,
            "credit": line.debit,
            "cost_center_department_id": line.cost_center_department_id,
            "line_description": f"Reversal: {line.line_description or ''}",
        }
        for line in original_lines
    ]

    reversal = create_journal_entry(
        db,
        entry_date=reversal_date,
        posting_period=reversal_date.strftime("%Y-%m"),
        financial_year=original.financial_year,
        description=f"Reversal of {original.entry_id}",
        source_type="REVERSAL",
        source_id=f"REV-{original.entry_id}",
        lines=reversal_lines,
        created_by=created_by,
    )

    reversal.reversal_of_source_id = original.source_id
    post_journal_entry(db, reversal.entry_id)

    return reversal


def account_balance(
    db: Session,
    account_code: str,
    as_of_date: date,
) -> Decimal:
    account = db.get(ChartOfAccount, account_code)

    if account is None:
        raise ValueError(f"Account not found: {account_code}")

    entries = (
        db.query(JournalEntry)
        .join(JournalLine, JournalEntry.entry_id == JournalLine.entry_id)
        .filter(
            JournalLine.account_code == account_code,
            JournalEntry.entry_date <= as_of_date,
            JournalEntry.status == "POSTED",
        )
        .all()
    )

    debit = Decimal("0.00")
    credit = Decimal("0.00")

    for entry in entries:
        for line in db.query(JournalLine).filter_by(
            entry_id=entry.entry_id,
            account_code=account_code,
        ).all():
            debit += money(line.debit)
            credit += money(line.credit)

    if account.normal_balance == "CREDIT":
        return credit - debit

    return debit - credit
def trial_balance(
    db: Session,
    start_date: date,
    end_date: date,
):
    results = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            func.coalesce(func.sum(JournalLine.debit), 0).label("debit"),
            func.coalesce(func.sum(JournalLine.credit), 0).label("credit"),
        )
        .join(JournalLine, JournalLine.account_code == ChartOfAccount.account_code)
        .join(JournalEntry, JournalEntry.entry_id == JournalLine.entry_id)
        .filter(
            JournalEntry.status == "POSTED",
            JournalEntry.entry_date >= start_date,
            JournalEntry.entry_date <= end_date,
        )
        .group_by(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
        )
        .order_by(ChartOfAccount.account_code)
        .all()
    )

    return [
        {
            "account_code": row.account_code,
            "account_name": row.account_name,
            "debit": money(row.debit),
            "credit": money(row.credit),
        }
        for row in results
    ]
def profit_and_loss(
    db: Session,
    start_date: date,
    end_date: date,
):
    results = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            func.coalesce(func.sum(JournalLine.debit), 0).label("debit"),
            func.coalesce(func.sum(JournalLine.credit), 0).label("credit"),
        )
        .join(JournalLine, JournalLine.account_code == ChartOfAccount.account_code)
        .join(JournalEntry, JournalEntry.entry_id == JournalLine.entry_id)
        .filter(
            JournalEntry.status == "POSTED",
            JournalEntry.entry_date >= start_date,
            JournalEntry.entry_date <= end_date,
            ChartOfAccount.is_group == "N",
            ChartOfAccount.account_type.in_(["INCOME", "EXPENSE"]),
        )
        .group_by(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
        )
        .order_by(ChartOfAccount.account_code)
        .all()
    )

    accounts = []
    revenue = Decimal("0.00")
    expenses = Decimal("0.00")

    for row in results:
        debit = money(row.debit)
        credit = money(row.credit)

        if row.account_type == "INCOME":
            amount = money(credit - debit)
            revenue += amount
        else:
            amount = money(debit - credit)
            expenses += amount

        accounts.append({
            "account_code": row.account_code,
            "account_name": row.account_name,
            "account_type": row.account_type,
            "amount": amount,
        })

    return {
        "accounts": accounts,
        "revenue": money(revenue),
        "expenses": money(expenses),
        "profit": money(revenue - expenses),
    }
def balance_sheet(
    db: Session,
    as_of_date: date,
    financial_year_start: date,
):
    results = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
            func.coalesce(func.sum(JournalLine.debit), 0).label("debit"),
            func.coalesce(func.sum(JournalLine.credit), 0).label("credit"),
        )
        .join(JournalLine, JournalLine.account_code == ChartOfAccount.account_code)
        .join(JournalEntry, JournalEntry.entry_id == JournalLine.entry_id)
        .filter(
            JournalEntry.status == "POSTED",
            JournalEntry.entry_date <= as_of_date,
            ChartOfAccount.is_group == "N",
            ChartOfAccount.account_type.in_(["ASSET", "LIABILITY", "EQUITY"]),
        )
        .group_by(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
        )
        .order_by(ChartOfAccount.account_code)
        .all()
    )

    accounts = []
    totals = {"ASSET": Decimal("0.00"), "LIABILITY": Decimal("0.00"), "EQUITY": Decimal("0.00")}

    for row in results:
        debit = money(row.debit)
        credit = money(row.credit)
        # Balance Sheet presentation:
        # Assets are debit-normal in presentation. Contra-assets such as
        # Accumulated Depreciation have credit balances and reduce assets.
        # Liabilities and equity are presented as credit minus debit.
        if row.account_type == "ASSET":
            balance = money(debit - credit)
        elif row.account_type in ("LIABILITY", "EQUITY"):
            balance = money(credit - debit)
        else:
            balance = Decimal("0.00")

        totals[row.account_type] += balance

        accounts.append({
            "account_code": row.account_code,
            "account_name": row.account_name,
            "account_type": row.account_type,
            "balance": balance,
        })

    pnl = profit_and_loss(db, financial_year_start, as_of_date)
    current_profit = pnl["profit"]

    return {
        "accounts": accounts,
        "assets": money(totals["ASSET"]),
        "liabilities": money(totals["LIABILITY"]),
        "equity": money(totals["EQUITY"]),
        "current_profit": current_profit,
        "liabilities_and_equity": money(
            totals["LIABILITY"] + totals["EQUITY"] + current_profit
        ),
        "difference": money(
            totals["ASSET"]
            - totals["LIABILITY"]
            - totals["EQUITY"]
            - current_profit
        ),
        "balanced": abs(money(
            totals["ASSET"]
            - totals["LIABILITY"]
            - totals["EQUITY"]
            - current_profit
        )) <= CENT,
    }
