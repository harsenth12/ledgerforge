
"""widen payroll run status

Revision ID: 91ef89503571
Revises: 9b55acd7fcb1
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91ef89503571"
down_revision: Union[str, Sequence[str], None] = "9b55acd7fcb1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=20),
            type_=sa.String(length=30),
            existing_nullable=False,
        )


def downgrade() -> None:
    bind = op.get_bind()

    long_statuses = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM payroll_runs
            WHERE LENGTH(status) > 20
            """
        )
    ).scalar_one()

    if long_statuses:
        raise RuntimeError(
            "Cannot downgrade: payroll_runs contains status values "
            "longer than 20 characters. Preserve the existing data."
        )

    with op.batch_alter_table("payroll_runs") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=30),
            type_=sa.String(length=20),
            existing_nullable=False,
        )
