"""add payroll run financial totals

Revision ID: bd6da9165f97
Revises: 3a08ceee979e
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bd6da9165f97"
down_revision: Union[str, Sequence[str], None] = "3a08ceee979e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "payroll_runs",
        sa.Column("employees_paid", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_runs",
        sa.Column("total_gross", sa.Numeric(14, 2), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_runs",
        sa.Column("total_deductions", sa.Numeric(14, 2), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_runs",
        sa.Column("total_net", sa.Numeric(14, 2), nullable=False, server_default="0"),
    )
    op.add_column(
        "payroll_runs",
        sa.Column(
            "total_employer_contributions",
            sa.Numeric(14, 2),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "payroll_runs",
        sa.Column(
            "total_employer_cost",
            sa.Numeric(14, 2),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    op.drop_column("payroll_runs", "total_employer_cost")
    op.drop_column("payroll_runs", "total_employer_contributions")
    op.drop_column("payroll_runs", "total_net")
    op.drop_column("payroll_runs", "total_deductions")
    op.drop_column("payroll_runs", "total_gross")
    op.drop_column("payroll_runs", "employees_paid")