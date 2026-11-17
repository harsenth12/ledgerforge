"""Create vendor and expense bill tables.

Revision ID: c9f4d2a18367
Revises: a29d22e5497d
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9f4d2a18367"
down_revision: Union[str, Sequence[str], None] = "a29d22e5497d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vendors",
        sa.Column("vendor_id", sa.String(length=30), nullable=False),
        sa.Column("vendor_name", sa.String(length=200), nullable=False),
        sa.Column("primary_expense_account", sa.String(length=10), nullable=False),
        sa.Column("payment_terms_days", sa.Integer(), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("gst_registration", sa.String(length=50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["primary_expense_account"],
            ["chart_of_accounts.account_code"],
        ),
        sa.PrimaryKeyConstraint("vendor_id"),
    )
    op.create_table(
        "expense_bills",
        sa.Column("expense_id", sa.String(length=30), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("category_account", sa.String(length=10), nullable=False),
        sa.Column("vendor_id", sa.String(length=30), nullable=False),
        sa.Column("bill_reference", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("department_id", sa.String(length=10), nullable=True),
        sa.Column("amount_excl_gst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("gst_rate_percent", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("gst_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("paid_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("payment_mode", sa.String(length=30), nullable=True),
        sa.Column("submitted_by", sa.String(length=20), nullable=True),
        sa.Column("approved_by", sa.String(length=20), nullable=True),
        sa.Column("ledger_entry_id", sa.String(length=30), nullable=True),
        sa.Column("payment_ledger_entry_id", sa.String(length=30), nullable=True),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["employees.employee_id"],
        ),
        sa.ForeignKeyConstraint(
            ["category_account"],
            ["chart_of_accounts.account_code"],
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.department_id"],
        ),
        sa.ForeignKeyConstraint(
            ["ledger_entry_id"],
            ["journal_entries.entry_id"],
        ),
        sa.ForeignKeyConstraint(
            ["payment_ledger_entry_id"],
            ["journal_entries.entry_id"],
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["employees.employee_id"],
        ),
        sa.ForeignKeyConstraint(
            ["vendor_id"],
            ["vendors.vendor_id"],
        ),
        sa.PrimaryKeyConstraint("expense_id"),
        sa.UniqueConstraint("vendor_id", "bill_reference"),
    )


def downgrade() -> None:
    op.drop_table("expense_bills")
    op.drop_table("vendors")
