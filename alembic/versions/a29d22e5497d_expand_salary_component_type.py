"""Allow longer salary component categories.

Revision ID: a29d22e5497d
Revises: 91ef89503571
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a29d22e5497d"
down_revision: Union[str, Sequence[str], None] = "91ef89503571"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _alter_component_type(existing_length: int, length: int) -> None:
    if op.get_bind().dialect.name == "sqlite":
        return

    for table in ("salary_components", "salary_structures"):
        op.alter_column(
            table,
            "component_type",
            existing_type=sa.String(length=existing_length),
            type_=sa.String(length=length),
            existing_nullable=False,
        )


def upgrade() -> None:
    _alter_component_type(20, 30)


def downgrade() -> None:
    _alter_component_type(30, 20)
