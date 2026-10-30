"""add accounting ledger tables

Revision ID: 312fd9dcdd37
Revises: 4da769a9a71d
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "312fd9dcdd37"
down_revision: Union[str, Sequence[str], None] = "4da769a9a71d"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "chart_of_accounts",
        sa.Column("account_code", sa.String(10), primary_key=True),
        sa.Column("account_name", sa.String(150), nullable=False),
        sa.Column("account_type", sa.String(20), nullable=False),
        sa.Column("normal_balance", sa.String(10), nullable=False),
        sa.Column("parent_code", sa.String(10), nullable=True),
        sa.Column("is_group", sa.String(1), nullable=False),
        sa.Column("statement", sa.String(30), nullable=False),
        sa.Column("is_active", sa.String(1), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_code"], ["chart_of_accounts.account_code"]
        ),
    )

    op.create_table(
        "journal_entries",
        sa.Column("entry_id", sa.String(30), primary_key=True),
        sa.Column("entry_date", sa.Date, nullable=False),
        sa.Column("posting_period", sa.String(7), nullable=False),
        sa.Column("financial_year", sa.String(10), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("source_id", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_debit", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_credit", sa.Numeric(14, 2), nullable=False),
        sa.Column("reversal_of_source_id", sa.String(50), nullable=True),
        sa.Column("created_by", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        
    )

    op.create_table(
        "journal_lines",
        sa.Column("line_id", sa.String(30), primary_key=True),
        sa.Column("entry_id", sa.String(30), nullable=False),
        sa.Column("line_no", sa.Integer, nullable=False),
        sa.Column("account_code", sa.String(10), nullable=False),
        sa.Column("debit", sa.Numeric(14, 2), nullable=False),
        sa.Column("credit", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "cost_center_department_id",
            sa.String(10),
            nullable=True,
        ),
        sa.Column("line_description", sa.String(300), nullable=True),
        sa.ForeignKeyConstraint(
            ["entry_id"], ["journal_entries.entry_id"]
        ),
        sa.ForeignKeyConstraint(
            ["account_code"], ["chart_of_accounts.account_code"]
        ),
        sa.ForeignKeyConstraint(
            ["cost_center_department_id"],
            ["departments.department_id"],
        ),
        sa.UniqueConstraint("entry_id", "line_no"),
    )


def downgrade() -> None:
    op.drop_table("journal_lines")
    op.drop_table("journal_entries")
    op.drop_table("chart_of_accounts")
