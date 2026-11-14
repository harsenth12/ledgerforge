
"""create company tables

Revision ID: 7687c20f00ef
Revises:
Create Date: 2026-10-21 11:53:48.933354
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "7687c20f00ef"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create company tables in dependency order."""

    op.create_table(
        "departments",
        sa.Column("department_id", sa.String(length=10), nullable=False),
        sa.Column("department_name", sa.String(length=100), nullable=False),
        sa.Column("cost_center", sa.String(length=20), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.PrimaryKeyConstraint("department_id"),
    )

    op.create_table(
        "roles",
        sa.Column("role_id", sa.String(length=10), nullable=False),
        sa.Column("department_id", sa.String(length=10), nullable=False),
        sa.Column("role_title", sa.String(length=100), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("grade", sa.String(length=100), nullable=False),
        sa.Column("band_min_annual", sa.Integer(), nullable=False),
        sa.Column("band_mid_annual", sa.Integer(), nullable=False),
        sa.Column("band_max_annual", sa.Integer(), nullable=False),
        sa.Column("overtime_eligible", sa.String(length=1), nullable=False),
        sa.Column("band_year", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.department_id"]
        ),
        sa.PrimaryKeyConstraint("role_id"),
    )
    op.create_index(
        "ix_roles_department_id", "roles", ["department_id"], unique=False
    )

    op.create_table(
        "employees",
        sa.Column("employee_id", sa.String(length=20), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("work_email", sa.String(length=255), nullable=False),
        sa.Column("gender", sa.String(length=30), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("hire_date", sa.Date(), nullable=False),
        sa.Column("exit_date", sa.Date(), nullable=True),
        sa.Column("employment_status", sa.String(length=30), nullable=False),
        sa.Column("employment_type", sa.String(length=30), nullable=False),
        sa.Column("department_id", sa.String(length=10), nullable=False),
        sa.Column("role_id", sa.String(length=10), nullable=False),
        sa.Column("manager_id", sa.String(length=20), nullable=True),
        sa.Column("work_location", sa.String(length=100), nullable=True),
        sa.Column("work_mode", sa.String(length=30), nullable=True),
        sa.Column("highest_education", sa.String(length=150), nullable=True),
        sa.Column("prior_experience_years", sa.Float(), nullable=True),
        sa.Column("career_gap_months", sa.Integer(), nullable=True),
        sa.Column("commute_distance_km", sa.Float(), nullable=True),
        sa.Column("pf_applicable", sa.String(length=1), nullable=True),
        sa.Column("esi_applicable", sa.String(length=1), nullable=True),
        sa.Column("notice_period_days", sa.Integer(), nullable=True),
        sa.Column("resignation_date", sa.Date(), nullable=True),
        sa.Column("exit_type", sa.String(length=50), nullable=True),
        sa.Column("exit_reason", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.department_id"]
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.role_id"]
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"], ["employees.employee_id"]
        ),
        sa.PrimaryKeyConstraint("employee_id"),
        sa.UniqueConstraint("work_email"),
    )
    op.create_index(
        "ix_employees_department_id",
        "employees",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        "ix_employees_manager_id",
        "employees",
        ["manager_id"],
        unique=False,
    )
    op.create_index(
        "ix_employees_role_id", "employees", ["role_id"], unique=False
    )

    op.create_table(
        "employee_assignments",
        sa.Column("assignment_id", sa.String(length=20), nullable=False),
        sa.Column("employee_id", sa.String(length=20), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("department_id", sa.String(length=10), nullable=False),
        sa.Column("role_id", sa.String(length=10), nullable=False),
        sa.Column("job_level", sa.Integer(), nullable=False),
        sa.Column("manager_id", sa.String(length=20), nullable=True),
        sa.Column("change_reason", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(
            ["employee_id"], ["employees.employee_id"]
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.department_id"]
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.role_id"]
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"], ["employees.employee_id"]
        ),
        sa.PrimaryKeyConstraint("assignment_id"),
    )
    op.create_index(
        "ix_assignments_department_id",
        "employee_assignments",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        "ix_assignments_effective_dates",
        "employee_assignments",
        ["effective_from", "effective_to"],
        unique=False,
    )
    op.create_index(
        "ix_assignments_employee_id",
        "employee_assignments",
        ["employee_id"],
        unique=False,
    )
    op.create_index(
        "ix_assignments_manager_id",
        "employee_assignments",
        ["manager_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop company tables in reverse dependency order."""

    op.drop_index(
        "ix_assignments_manager_id", table_name="employee_assignments"
    )
    op.drop_index(
        "ix_assignments_employee_id", table_name="employee_assignments"
    )
    op.drop_index(
        "ix_assignments_effective_dates", table_name="employee_assignments"
    )
    op.drop_index(
        "ix_assignments_department_id", table_name="employee_assignments"
    )
    op.drop_table("employee_assignments")

    op.drop_index("ix_employees_role_id", table_name="employees")
    op.drop_index("ix_employees_manager_id", table_name="employees")
    op.drop_index("ix_employees_department_id", table_name="employees")
    op.drop_table("employees")

    op.drop_index("ix_roles_department_id", table_name="roles")
    op.drop_table("roles")

    op.drop_table("departments")
