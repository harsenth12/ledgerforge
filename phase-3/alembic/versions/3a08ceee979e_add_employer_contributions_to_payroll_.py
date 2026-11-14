"""add employer contributions to payroll items

Revision ID: 3a08ceee979e
Revises: dd8e669dc775
Create Date: 2026-11-02 23:38:51.163413
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3a08ceee979e"
down_revision: Union[str, Sequence[str], None] = "dd8e669dc775"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "payroll_items",
        sa.Column(
            "pf_employer",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0",
        ),
    )

    op.add_column(
        "payroll_items",
        sa.Column(
            "esi_employer",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    op.drop_column("payroll_items", "esi_employer")
    op.drop_column("payroll_items", "pf_employer")