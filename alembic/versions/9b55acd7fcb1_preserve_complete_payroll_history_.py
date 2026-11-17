
"""preserve complete payroll history metadata

Revision ID: 9b55acd7fcb1
Revises: d6ee1f12acbb
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9b55acd7fcb1"
down_revision: Union[str, Sequence[str], None] = "d6ee1f12acbb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove the incorrect employee FK from historical user actor IDs.
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.drop_constraint(
            "fk_payroll_runs_approved_by",
            type_="foreignkey",
        )

        batch_op.add_column(sa.Column("pay_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("run_by", sa.String(30), nullable=True))
        batch_op.add_column(
            sa.Column("calculation_version", sa.String(100), nullable=True)
        )

    with op.batch_alter_table("payroll_items") as batch_op:
        batch_op.add_column(sa.Column("period_start", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("period_end", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column("department_id", sa.String(10), nullable=True)
        )
        batch_op.add_column(sa.Column("role_id", sa.String(10), nullable=True))
        batch_op.add_column(
            sa.Column("calendar_days", sa.Numeric(6, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("days_employed", sa.Numeric(6, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("lop_days", sa.Numeric(6, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("payable_days", sa.Numeric(6, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("monthly_fixed_gross", sa.Numeric(12, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("earned_fixed_pay", sa.Numeric(12, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("overtime_hours_paid", sa.Numeric(8, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("variable_pay_type", sa.String(30), nullable=True)
        )
        batch_op.add_column(
            sa.Column("employer_cost", sa.Numeric(12, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("calculation_note", sa.Text(), nullable=True)
        )


def downgrade() -> None:
    # Do not restore the employee FK if historical user IDs would violate it.
    bind = op.get_bind()
    invalid_approvers = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM payroll_runs
            WHERE approved_by IS NOT NULL
              AND approved_by NOT IN (
                  SELECT employee_id FROM employees
              )
            """
        )
    ).scalar_one()

    if invalid_approvers:
        raise RuntimeError(
            "Cannot downgrade: payroll_runs.approved_by contains historical "
            "user IDs that do not reference employees. Preserve the data."
        )

    with op.batch_alter_table("payroll_items") as batch_op:
        batch_op.drop_column("calculation_note")
        batch_op.drop_column("employer_cost")
        batch_op.drop_column("variable_pay_type")
        batch_op.drop_column("overtime_hours_paid")
        batch_op.drop_column("earned_fixed_pay")
        batch_op.drop_column("monthly_fixed_gross")
        batch_op.drop_column("payable_days")
        batch_op.drop_column("lop_days")
        batch_op.drop_column("days_employed")
        batch_op.drop_column("calendar_days")
        batch_op.drop_column("role_id")
        batch_op.drop_column("department_id")
        batch_op.drop_column("period_end")
        batch_op.drop_column("period_start")

    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.drop_column("calculation_version")
        batch_op.drop_column("run_by")
        batch_op.drop_column("pay_date")
        batch_op.create_foreign_key(
            "fk_payroll_runs_approved_by",
            "employees",
            ["approved_by"],
            ["employee_id"],
        )
