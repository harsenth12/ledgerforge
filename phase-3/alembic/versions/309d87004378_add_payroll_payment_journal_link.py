"""add payroll payment journal link

Revision ID: 309d87004378
Revises: bd6da9165f97
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "309d87004378"
down_revision: Union[str, Sequence[str], None] = "bd6da9165f97"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.add_column(
            sa.Column("payment_journal_entry_id", sa.String(30), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_payroll_runs_payment_journal_entry_id",
            ["payment_journal_entry_id"],
        )
        batch_op.create_foreign_key(
            "fk_payroll_runs_payment_journal_entry_id",
            "journal_entries",
            ["payment_journal_entry_id"],
            ["entry_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.drop_constraint(
            "fk_payroll_runs_payment_journal_entry_id",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "uq_payroll_runs_payment_journal_entry_id",
            type_="unique",
        )
        batch_op.drop_column("payment_journal_entry_id")