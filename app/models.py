
from datetime import date, datetime

from sqlalchemy import (
    String,
    Date,
    DateTime,
    Integer,
    Float,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )
    department_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    cost_center: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    description: Mapped[str | None] = mapped_column(
        String(300), nullable=True
    )


class Role(Base):
    __tablename__ = "roles"

    __table_args__ = (
        Index("ix_roles_department_id", "department_id"),
    )

    role_id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_title: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    grade: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    band_min_annual: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    band_mid_annual: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    band_max_annual: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    overtime_eligible: Mapped[str] = mapped_column(
        String(1), nullable=False
    )
    band_year: Mapped[int] = mapped_column(
        Integer, nullable=False
    )


class Employee(Base):
    __tablename__ = "employees"

    __table_args__ = (
        Index("ix_employees_department_id", "department_id"),
        Index("ix_employees_role_id", "role_id"),
        Index("ix_employees_manager_id", "manager_id"),
    )

    employee_id: Mapped[str] = mapped_column(
        String(20), primary_key=True
    )
    first_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    last_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    full_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    work_email: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True
    )
    gender: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )
    date_of_birth: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )
    hire_date: Mapped[date] = mapped_column(
        Date, nullable=False
    )
    exit_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )
    employment_status: Mapped[str] = mapped_column(
        String(30), nullable=False
    )
    employment_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_id: Mapped[str] = mapped_column(
        ForeignKey("roles.role_id"), nullable=False
    )
    manager_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    work_location: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    work_mode: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )
    highest_education: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    prior_experience_years: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    career_gap_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    commute_distance_km: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    pf_applicable: Mapped[str | None] = mapped_column(
        String(1), nullable=True
    )
    esi_applicable: Mapped[str | None] = mapped_column(
        String(1), nullable=True
    )
    notice_period_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    resignation_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )
    exit_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    exit_reason: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )


class EmployeeAssignment(Base):
    __tablename__ = "employee_assignments"

    __table_args__ = (
        Index("ix_assignments_employee_id", "employee_id"),
        Index("ix_assignments_department_id", "department_id"),
        Index("ix_assignments_manager_id", "manager_id"),
        Index(
            "ix_assignments_effective_dates",
            "effective_from",
            "effective_to",
        ),
    )

    assignment_id: Mapped[str] = mapped_column(
        String(20), primary_key=True
    )
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    effective_from: Mapped[date] = mapped_column(
        Date, nullable=False
    )
    effective_to: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_id: Mapped[str] = mapped_column(
        ForeignKey("roles.role_id"), nullable=False
    )
    job_level: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    manager_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    change_reason: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
