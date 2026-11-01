
from datetime import date
from decimal import Decimal
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models import (
    Invoice,
    InvoiceItem,
    InvoicePayment,
    JournalEntry,
)
from app.services.accounting_service import (
    create_journal_entry,
    post_journal_entry,
    reverse_journal_entry,
    money,
)

AR_ACCOUNT = "1100"
BANK_ACCOUNT = "1001"
GST_ACCOUNT = "2200"


def _financial_year(d):
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def send_invoice(db: Session, invoice_id: str, created_by=None):
    invoice = db.get(Invoice, invoice_id)

    if not invoice:
        raise ValueError("Invoice not found.")

    if invoice.status.upper() != "DRAFT":
        raise ValueError("Only draft invoices can be sent.")

    if invoice.ledger_entry_id:
        raise ValueError("Invoice already has a ledger entry.")

    items = (
        db.query(InvoiceItem)
        .filter_by(invoice_id=invoice_id)
        .order_by(InvoiceItem.line_no)
        .all()
    )

    if not items:
        raise ValueError("Invoice must contain at least one item.")

    item_subtotal = money(
        sum((money(item.amount) for item in items), Decimal("0"))
    )

    if item_subtotal != money(invoice.subtotal):
        raise ValueError("Invoice items do not match invoice subtotal.")

    if money(invoice.total_amount) != money(
        invoice.subtotal + invoice.gst_amount
    ):
        raise ValueError("Invoice total must equal subtotal plus GST.")

    lines = [
        {
            "account_code": AR_ACCOUNT,
            "debit": invoice.total_amount,
            "credit": 0,
            "line_description": f"Receivable: {invoice.invoice_number}",
        }
    ]

    for item in items:
        lines.append({
            "account_code": item.revenue_account,
            "debit": 0,
            "credit": item.amount,
            "line_description": item.description,
        })

    if money(invoice.gst_amount) > 0:
        lines.append({
            "account_code": GST_ACCOUNT,
            "debit": 0,
            "credit": invoice.gst_amount,
            "line_description": f"GST: {invoice.invoice_number}",
        })

    entry = create_journal_entry(
        db,
        entry_date=invoice.invoice_date,
        posting_period=invoice.invoice_date.strftime("%Y-%m"),
        financial_year=_financial_year(invoice.invoice_date),
        description=f"Sales invoice {invoice.invoice_number}",
        source_type="SALES_INVOICE",
        source_id=invoice.invoice_id,
        lines=lines,
        created_by=created_by,
    )

    post_journal_entry(db, entry.entry_id)

    invoice.ledger_entry_id = entry.entry_id
    invoice.status = "SENT"

    db.flush()
    return invoice


def record_payment(
    db: Session,
    invoice_id: str,
    *,
    payment_id: str,
    payment_date: date,
    amount,
    payment_mode: str,
    reference_no=None,
    received_by=None,
):
    invoice = db.get(Invoice, invoice_id)

    if not invoice:
        raise ValueError("Invoice not found.")

    if invoice.status.upper() not in (
        "SENT",
        "PARTIALLY_PAID",
        "OVERDUE",
    ):
        raise ValueError("Invoice is not open for payment.")

    amount = money(amount)

    if amount <= 0 or amount > money(invoice.balance_due):
        raise ValueError(
            "Payment must be positive and cannot exceed balance due."
        )

    if db.get(InvoicePayment, payment_id):
        raise ValueError("Payment ID already exists.")

    entry = create_journal_entry(
        db,
        entry_date=payment_date,
        posting_period=payment_date.strftime("%Y-%m"),
        financial_year=_financial_year(payment_date),
        description=f"Payment received for {invoice.invoice_number}",
        source_type="INVOICE_PAYMENT",
        source_id=payment_id,
        lines=[
            {
                "account_code": BANK_ACCOUNT,
                "debit": amount,
                "credit": 0,
                "line_description": "Customer payment received",
            },
            {
                "account_code": AR_ACCOUNT,
                "debit": 0,
                "credit": amount,
                "line_description": (
                    f"Receivable settlement: {invoice.invoice_number}"
                ),
            },
        ],
        created_by=received_by,
    )

    post_journal_entry(db, entry.entry_id)

    payment = InvoicePayment(
        payment_id=payment_id,
        invoice_id=invoice_id,
        payment_date=payment_date,
        amount=amount,
        payment_mode=payment_mode,
        reference_no=reference_no,
        received_by=received_by,
        ledger_entry_id=entry.entry_id,
    )

    db.add(payment)

    invoice.amount_paid = money(invoice.amount_paid + amount)
    invoice.balance_due = money(invoice.total_amount - invoice.amount_paid)
    invoice.last_payment_date = payment_date

    invoice.status = (
        "PAID"
        if invoice.balance_due == 0
        else "PARTIALLY_PAID"
    )

    db.flush()
    return payment


def cancel_invoice(db: Session, invoice_id: str, cancelled_by=None):
    invoice = db.get(Invoice, invoice_id)

    if not invoice:
        raise ValueError("Invoice not found.")

    if invoice.status.upper() == "CANCELLED":
        raise ValueError("Invoice is already cancelled.")

    if invoice.status.upper() == "DRAFT":
        invoice.status = "CANCELLED"
        db.flush()
        return invoice

    if (
        invoice.status.upper() == "PAID"
        or money(invoice.amount_paid) > 0
    ):
        raise ValueError(
            "An invoice with payments cannot be cancelled. "
            "Refund or credit-note workflow is required."
        )

    if not invoice.ledger_entry_id:
        raise ValueError("Posted invoice has no linked journal entry.")

    original = db.get(JournalEntry, invoice.ledger_entry_id)

    if not original or original.status != "POSTED":
        raise ValueError("Original invoice journal entry is not posted.")

    reverse_journal_entry(
        db,
        original.entry_id,
        reversal_date=date.today(),
        created_by=cancelled_by,
    )

    invoice.status = "CANCELLED"
    invoice.balance_due = Decimal("0.00")

    db.flush()
    return invoice


def refresh_overdue_status(db: Session, as_of: date | None = None):
    as_of = as_of or date.today()
    count = 0

    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.status.in_(["SENT", "PARTIALLY_PAID"])
        )
        .all()
    )

    for invoice in invoices:
        if (
            invoice.due_date < as_of
            and money(invoice.balance_due) > 0
        ):
            invoice.status = "OVERDUE"
            count += 1

    db.flush()
    return count


def receivables_list(db: Session):
    from app.models import Client

    statuses = [
        "SENT",
        "PARTIALLY_PAID",
        "OVERDUE",
    ]

    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.status.in_(statuses),
            Invoice.balance_due > 0,
        )
        .all()
    )

    result = {}

    for invoice in invoices:
        client = db.get(Client, invoice.client_id)

        if not client:
            continue

        if client.client_id not in result:
            result[client.client_id] = {
                "client_id": client.client_id,
                "client_name": client.client_name,
                "invoice_count": 0,
                "total_due": Decimal("0.00"),
            }

        result[client.client_id]["invoice_count"] += 1
        result[client.client_id]["total_due"] += money(
            invoice.balance_due
        )

    return [
        {
            **item,
            "total_due": str(money(item["total_due"])),
        }
        for item in result.values()
    ]
