"""add employee mapping to users

Revision ID: 8577629f111f
Revises: 2b083df5d613
Create Date: 2026-11-02 17:53:40.370822

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8577629f111f'
down_revision: Union[str, Sequence[str], None] = '2b083df5d613'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("employee_id", sa.String(length=20), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_users_employee_id",
            "employees",
            ["employee_id"],
            ["employee_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint(
            "fk_users_employee_id",
            type_="foreignkey",
        )
        batch_op.drop_column("employee_id")