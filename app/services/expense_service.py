
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import ExpenseBill, Vendor, Employee
from app.services.accounting_service import (
    create_journal_entry,
    post_journal_entry,
    money,
)

EXPENSE_PAYABLE_ACCOUNT = "2001"
GST_INPUT_ACCOUNT = "1200"
BANK_ACCOUNT = "1001"


def _financial_year(d):
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def detect_duplicate_bill(db: Session, vendor_id: str, bill_reference: str):
    normalized_reference = bill_reference.strip().casefold()

    bills = db.query(ExpenseBill).filter(
        ExpenseBill.vendor_id == vendor_id
    ).all()

    return any(
        bill.bill_reference.strip().casefold() == normalized_reference
        for bill in bills
    )


def submit_expense(
    db: Session,
    *,
    expense_id: str,
    expense_date: date,
    vendor_id: str,
    bill_reference: str,
    description: str,
    category_account: str,
    amount_excl_gst,
    gst_rate_percent,
    gst_amount,
    due_date: date,
    submitted_by: str,
    department_id=None,
):
    if db.get(Vendor, vendor_id) is None:
        raise ValueError("Vendor not found.")

    if not db.get(Employee, submitted_by):
        raise ValueError("Submitting employee not found.")

    if db.get(ExpenseBill, expense_id):
        raise ValueError("Expense ID already exists.")

    if detect_duplicate_bill(db, vendor_id, bill_reference):
        raise ValueError("Duplicate bill detected for this vendor.")

    amount_excl_gst = money(amount_excl_gst)
    gst_amount = money(gst_amount)
    total_amount = money(amount_excl_gst + gst_amount)

    if amount_excl_gst <= 0 or gst_amount < 0:
        raise ValueError(
            "Expense amount must be positive and GST cannot be negative."
        )

    bill = ExpenseBill(
        expense_id=expense_id,
        expense_date=expense_date,
        category_account=category_account,
        vendor_id=vendor_id,
        bill_reference=bill_reference.strip(),
        description=description,
        department_id=department_id,
        amount_excl_gst=amount_excl_gst,
        gst_rate_percent=money(gst_rate_percent),
        gst_amount=gst_amount,
        total_amount=total_amount,
        due_date=due_date,
        status="SUBMITTED",
        submitted_by=submitted_by,
    )

    db.add(bill)
    db.flush()
    return bill


def approve_expense(
    db: Session,
    expense_id: str,
    *,
    approved_by: str,
    actor_user_id: str | None = None,
):
    bill = db.get(ExpenseBill, expense_id)

    if not bill:
        raise ValueError("Expense bill not found.")

    if bill.status.upper() != "SUBMITTED":
        raise ValueError("Only submitted bills can be approved.")

    if bill.submitted_by == approved_by:
        raise ValueError("Submitter cannot approve their own bill.")

    if not db.get(Employee, approved_by):
        raise ValueError("Approving employee not found.")

    lines = [
        {
            "account_code": bill.category_account,
            "debit": bill.amount_excl_gst,
            "credit": 0,
            "line_description": f"Expense: {bill.bill_reference}",
        }
    ]

    if money(bill.gst_amount) > 0:
        lines.append({
            "account_code": GST_INPUT_ACCOUNT,
            "debit": bill.gst_amount,
            "credit": 0,
            "line_description": f"Input GST: {bill.bill_reference}",
        })

    lines.append({
        "account_code": EXPENSE_PAYABLE_ACCOUNT,
        "debit": 0,
        "credit": bill.total_amount,
        "line_description": f"Payable: {bill.bill_reference}",
    })

    entry = create_journal_entry(
        db,
        entry_date=bill.expense_date,
        posting_period=bill.expense_date.strftime("%Y-%m"),
        financial_year=_financial_year(bill.expense_date),
        description=f"Approved expense bill {bill.bill_reference}",
        source_type="EXPENSE_BILL",
        source_id=bill.expense_id,
        lines=lines,
        created_by=actor_user_id or approved_by,
    )

    post_journal_entry(db, entry.entry_id)

    bill.ledger_entry_id = entry.entry_id
    bill.approved_by = approved_by
    bill.status = "APPROVED"

    db.flush()
    return bill


def pay_expense(
    db: Session,
    expense_id: str,
    *,
    payment_date: date,
    payment_mode: str,
    paid_by=None,
):
    bill = db.get(ExpenseBill, expense_id)

    if not bill:
        raise ValueError("Expense bill not found.")

    if bill.status.upper() != "APPROVED":
        raise ValueError("Only approved bills can be paid.")

    if bill.payment_ledger_entry_id:
        raise ValueError("Expense bill has already been paid.")

    entry = create_journal_entry(
        db,
        entry_date=payment_date,
        posting_period=payment_date.strftime("%Y-%m"),
        financial_year=_financial_year(payment_date),
        description=f"Payment for expense bill {bill.bill_reference}",
        source_type="EXPENSE_PAYMENT",
        source_id=bill.expense_id,
        lines=[
            {
                "account_code": EXPENSE_PAYABLE_ACCOUNT,
                "debit": bill.total_amount,
                "credit": 0,
                "line_description": "Accounts payable settlement",
            },
            {
                "account_code": BANK_ACCOUNT,
                "debit": 0,
                "credit": bill.total_amount,
                "line_description": "Vendor payment",
            },
        ],
        created_by=paid_by,
    )

    post_journal_entry(db, entry.entry_id)

    bill.payment_ledger_entry_id = entry.entry_id
    bill.paid_date = payment_date
    bill.payment_mode = payment_mode
    bill.status = "PAID"

    db.flush()
    return bill


def spend_report_by_vendor_and_month(db: Session):
    month_label = func.strftime("%Y-%m", ExpenseBill.expense_date)

    results = (
        db.query(
            Vendor.vendor_id,
            Vendor.vendor_name,
            month_label.label("month"),
            func.sum(ExpenseBill.total_amount).label("total_spend"),
        )
        .join(ExpenseBill, ExpenseBill.vendor_id == Vendor.vendor_id)
        .group_by(
            Vendor.vendor_id,
            Vendor.vendor_name,
            month_label,
        )
        .order_by(month_label, Vendor.vendor_name)
        .all()
    )

    return [
        {
            "vendor_id": row.vendor_id,
            "vendor_name": row.vendor_name,
            "month": row.month,
            "total_spend": float(row.total_spend or 0),
        }
        for row in results
    ]
