"""add payroll run accounting fields

Revision ID: dd8e669dc775
Revises: 3cb18647c011
"""

from alembic import op
import sqlalchemy as sa

revision = "dd8e669dc775"
down_revision = "3cb18647c011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.add_column(
            sa.Column("journal_entry_id", sa.String(30), nullable=True)
        )
        batch_op.add_column(
            sa.Column("idempotency_key", sa.String(100), nullable=True)
        )
        batch_op.add_column(
            sa.Column("approved_by", sa.String(20), nullable=True)
        )
        batch_op.add_column(
            sa.Column("approved_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("paid_at", sa.DateTime(), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_payroll_runs_journal_entry", ["journal_entry_id"]
        )
        batch_op.create_unique_constraint(
            "uq_payroll_runs_idempotency_key", ["idempotency_key"]
        )
        batch_op.create_foreign_key(
            "fk_payroll_runs_approved_by",
            "employees",
            ["approved_by"],
            ["employee_id"],
        )
        batch_op.create_foreign_key(
            "fk_payroll_runs_journal_entry",
            "journal_entries",
            ["journal_entry_id"],
            ["entry_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.drop_constraint(
            "fk_payroll_runs_journal_entry", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_payroll_runs_approved_by", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "uq_payroll_runs_idempotency_key", type_="unique"
        )
        batch_op.drop_constraint(
            "uq_payroll_runs_journal_entry", type_="unique"
        )
        batch_op.drop_column("paid_at")
        batch_op.drop_column("approved_at")
        batch_op.drop_column("approved_by")
        batch_op.drop_column("idempotency_key")
        batch_op.drop_column("journal_entry_id")