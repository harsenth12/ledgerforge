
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
    """Remove the source uniqueness constraint if it exists."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    unique_constraints = inspector.get_unique_constraints(
        "journal_entries"
    )

    target_columns = {"source_type", "source_id"}

    for constraint in unique_constraints:
        columns = set(constraint.get("column_names") or [])

        if columns == target_columns:
            constraint_name = constraint.get("name")

            if constraint_name:
                op.drop_constraint(
                    constraint_name,
                    "journal_entries",
                    type_="unique",
                )
            break


def downgrade() -> None:
    """Restore the original source uniqueness constraint."""
    op.create_unique_constraint(
        "uq_journal_entries_source_type_source_id",
        "journal_entries",
        ["source_type", "source_id"],
    )
