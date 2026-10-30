
"""allow multiple journal entries per source

Revision ID: 4f5e30011010
Revises: 312fd9dcdd37
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "4f5e30011010"
down_revision: Union[str, Sequence[str], None] = "312fd9dcdd37"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table(
        "journal_entries",
        naming_convention={
            "uq": "uq_%(table_name)s_%(column_0_name)s_%(column_1_name)s"
        },
    ) as batch_op:
        batch_op.drop_constraint(
            "uq_journal_entries_source_type_source_id",
            type_="unique",
        )

def downgrade() -> None:
    with op.batch_alter_table("journal_entries") as batch_op:
        batch_op.create_unique_constraint(
            None,
            ["source_type", "source_id"],
        )