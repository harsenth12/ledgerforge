from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    String,
    Date,
    DateTime,
    Integer,
    Float,
    Numeric,
    ForeignKey,
    Index,
    UniqueConstraint,
    Boolean,
    event,
    inspect,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, Session

from .database import Base

from sqlalchemy import Text
from sqlalchemy.orm import relationship


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(100), nullable=False)
    cost_center: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)


class Role(Base):
    __tablename__ = "roles"

    __table_args__ = (
        Index("ix_roles_department_id", "department_id"),
    )

    role_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_title: Mapped[str] = mapped_column(String(100), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    grade: Mapped[str] = mapped_column(String(100), nullable=False)
    band_min_annual: Mapped[int] = mapped_column(Integer, nullable=False)
    band_mid_annual: Mapped[int] = mapped_column(Integer, nullable=False)
    band_max_annual: Mapped[int] = mapped_column(Integer, nullable=False)
    overtime_eligible: Mapped[str] = mapped_column(String(1), nullable=False)
    band_year: Mapped[int] = mapped_column(Integer, nullable=False)


class Employee(Base):
    __tablename__ = "employees"

    __table_args__ = (
        Index("ix_employees_department_id", "department_id"),
        Index("ix_employees_role_id", "role_id"),
        Index("ix_employees_manager_id", "manager_id"),
    )

    employee_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    work_email: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True
    )
    gender: Mapped[str | None] = mapped_column(String(30), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    hire_date: Mapped[date] = mapped_column(Date, nullable=False)
    exit_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_status: Mapped[str] = mapped_column(String(30), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_id: Mapped[str] = mapped_column(
        ForeignKey("roles.role_id"), nullable=False
    )
    manager_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    work_location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(30), nullable=True)
    highest_education: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    prior_experience_years: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    career_gap_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    commute_distance_km: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    pf_applicable: Mapped[str | None] = mapped_column(String(1), nullable=True)
    esi_applicable: Mapped[str | None] = mapped_column(String(1), nullable=True)
    notice_period_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    resignation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    exit_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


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

    assignment_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    department_id: Mapped[str] = mapped_column(
        ForeignKey("departments.department_id"), nullable=False
    )
    role_id: Mapped[str] = mapped_column(
        ForeignKey("roles.role_id"), nullable=False
    )
    job_level: Mapped[int] = mapped_column(Integer, nullable=False)
    manager_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    change_reason: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )


class SalaryComponent(Base):
    __tablename__ = "salary_components"

    component_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(String(30), nullable=False)
    taxable: Mapped[str] = mapped_column(String(10), nullable=False)
    calculation_rule: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    is_fixed: Mapped[str] = mapped_column(String(10), nullable=False)


class SalaryRevision(Base):
    __tablename__ = "salary_revisions"

    __table_args__ = (
        Index(
            "ix_salary_revisions_employee_date",
            "employee_id",
            "effective_from",
        ),
    )

    revision_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    revision_reason: Mapped[str] = mapped_column(String(100), nullable=False)
    previous_annual_fixed: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    new_annual_fixed: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    pct_change: Mapped[Decimal | None] = mapped_column(
        Numeric(7, 2), nullable=True
    )
    role_id_after: Mapped[str | None] = mapped_column(
        ForeignKey("roles.role_id"), nullable=True
    )
    approved_by: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )


class SalaryStructure(Base):
    __tablename__ = "salary_structures"

    __table_args__ = (
        Index(
            "ix_salary_structures_employee_dates",
            "employee_id",
            "effective_from",
            "effective_to",
        ),
        Index("ix_salary_structures_revision_id", "revision_id"),
    )

    structure_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    component_id: Mapped[str] = mapped_column(
        ForeignKey("salary_components.component_id"), nullable=False
    )
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(String(30), nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    revision_id: Mapped[str] = mapped_column(
        ForeignKey("salary_revisions.revision_id"), nullable=False
    )


class Attendance(Base):
    __tablename__ = "attendance"

    __table_args__ = (
        Index("ix_attendance_employee_date", "employee_id", "attendance_date"),
    )

    attendance_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False)
    weekday: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    leave_type_code: Mapped[str | None] = mapped_column(
        ForeignKey("leave_types.leave_type_code"), nullable=True
    )
    check_in: Mapped[str | None] = mapped_column(String(10), nullable=True)
    check_out: Mapped[str | None] = mapped_column(String(10), nullable=True)
    hours_worked: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    overtime_hours: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    late_flag: Mapped[str | None] = mapped_column(String(1), nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    data_quality_flag: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    department_id: Mapped[str | None] = mapped_column(
        ForeignKey("departments.department_id"), nullable=True
    )


class LeaveType(Base):
    __tablename__ = "leave_types"

    leave_type_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    leave_type_name: Mapped[str] = mapped_column(String(100), nullable=False)
    pay_type: Mapped[str] = mapped_column(String(20), nullable=False)
    annual_quota_days: Mapped[int] = mapped_column(Integer, nullable=False)
    prorated_for_joiners: Mapped[str] = mapped_column(String(1), nullable=False)
    carry_forward_allowed: Mapped[str] = mapped_column(String(1), nullable=False)
    max_carry_forward_days: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    policy_note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    __table_args__ = (
        Index(
            "ix_leave_requests_employee_dates",
            "employee_id",
            "start_date",
            "end_date",
        ),
        Index("ix_leave_requests_status", "status"),
    )

    leave_request_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )
    leave_type_code: Mapped[str] = mapped_column(
        ForeignKey("leave_types.leave_type_code"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    applied_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    approver_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    decided_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class LeaveBalance(Base):
    __tablename__ = "leave_balances"

    __table_args__ = (
        Index("ix_leave_balances_employee_fy", "employee_id", "financial_year"),
    )

    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), primary_key=True
    )
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    financial_year: Mapped[str] = mapped_column(String(20), nullable=False)
    cl_entitlement: Mapped[int] = mapped_column(Integer, nullable=False)
    cl_used: Mapped[int] = mapped_column(Integer, nullable=False)
    cl_balance: Mapped[int] = mapped_column(Integer, nullable=False)
    sl_entitlement: Mapped[int] = mapped_column(Integer, nullable=False)
    sl_used: Mapped[int] = mapped_column(Integer, nullable=False)
    sl_balance: Mapped[int] = mapped_column(Integer, nullable=False)
    el_used_fy: Mapped[int] = mapped_column(Integer, nullable=False)
    el_balance: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False
    )
    pending_days: Mapped[int] = mapped_column(Integer, nullable=False)


class Holiday(Base):
    __tablename__ = "holidays"

    holiday_date: Mapped[date] = mapped_column(Date, primary_key=True)
    holiday_name: Mapped[str] = mapped_column(String(200), nullable=False)
    holiday_type: Mapped[str] = mapped_column(String(50), nullable=False)
    weekday: Mapped[str] = mapped_column(String(15), nullable=False)
    falls_on_weekend: Mapped[str] = mapped_column(String(1), nullable=False)
    calendar_note: Mapped[str | None] = mapped_column(String(300), nullable=True)



class PayrollRun(Base):
    __tablename__ = "payroll_runs"

    run_id: Mapped[str] = mapped_column(String(30), primary_key=True)

    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    pay_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="DRAFT"
    )

    employees_paid: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    total_gross: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )
    total_deductions: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )
    total_net: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )
    total_employer_contributions: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )
    total_employer_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )

    journal_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id"),
        nullable=True,
        unique=True,
    )
    payment_journal_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id"),
        nullable=True,
        unique=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )

    # Historical actor IDs, not employee foreign keys.
    run_by: Mapped[str | None] = mapped_column(String(30), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(30), nullable=True)
    calculation_version: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )




class PayrollItem(Base):
    __tablename__ = "payroll_items"

    payroll_item_id: Mapped[str] = mapped_column(
        String(30), primary_key=True
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("payroll_runs.run_id"), nullable=False
    )
    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=False
    )

    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    department_id: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )
    role_id: Mapped[str | None] = mapped_column(String(10), nullable=True)

    calendar_days: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    days_employed: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    lop_days: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    payable_days: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )

    monthly_fixed_gross: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    earned_fixed_pay: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    overtime_hours_paid: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    variable_pay_type: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )

    basic: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    hra: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    conveyance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    medical: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    special_allowance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    overtime_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    variable_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )

    gross_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    pf_employee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    esi_employee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    pf_employer: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    esi_employer: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )

    professional_tax: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    tds: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )
    other_deductions: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=0
    )

    total_deductions: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    net_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    employer_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    calculation_note: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    __table_args__ = (
        UniqueConstraint("run_id", "employee_id"),
    )


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    username: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    employee_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

class ChartOfAccount(Base):
    __tablename__ = "chart_of_accounts"

    account_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    account_name: Mapped[str] = mapped_column(String(150), nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False)
    normal_balance: Mapped[str] = mapped_column(String(10), nullable=False)
    parent_code: Mapped[str | None] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=True
    )
    is_group: Mapped[str] = mapped_column(String(1), nullable=False)
    statement: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[str] = mapped_column(String(1), nullable=False)


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    # No source_type/source_id unique constraint:
    # multiple journal entries may legitimately share a source reference.

    entry_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    posting_period: Mapped[str] = mapped_column(String(7), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(10), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_id: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    total_debit: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    total_credit: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    reversal_of_source_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    created_by: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class JournalLine(Base):
    __tablename__ = "journal_lines"

    __table_args__ = (
        UniqueConstraint("entry_id", "line_no"),
    )

    line_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    entry_id: Mapped[str] = mapped_column(
        ForeignKey("journal_entries.entry_id"), nullable=False
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    account_code: Mapped[str] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=False
    )
    debit: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    credit: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_center_department_id: Mapped[str | None] = mapped_column(
        ForeignKey("departments.department_id"), nullable=True
    )
    line_description: Mapped[str | None] = mapped_column(
        String(300), nullable=True
    )


def _database_entry_status(session: Session, entry_id: str):
    """Read the persisted journal-entry status from the database."""
    return session.connection().execute(
        select(JournalEntry.status).where(
            JournalEntry.entry_id == entry_id
        )
    ).scalar_one_or_none()


@event.listens_for(Session, "before_flush")
def protect_posted_journal_entries(session, flush_context, instances):

    # Protect journal entries.
    # DRAFT -> POSTED is allowed; later modifications are blocked.
    for obj in session.dirty:
        if isinstance(obj, JournalEntry):
            persisted_status = _database_entry_status(
                session, obj.entry_id
            )

            if (
                persisted_status == "POSTED"
                and session.is_modified(
                    obj, include_collections=False
                )
            ):
                raise ValueError(
                    "Posted journal entries cannot be modified."
                )

    # Protect existing journal lines from modification or deletion.
    for obj in list(session.dirty) + list(session.deleted):
        if isinstance(obj, JournalLine):
            state = inspect(obj)
            old_ids = state.attrs.entry_id.history.deleted
            entry_ids = set(old_ids) | {obj.entry_id}

            for entry_id in entry_ids:
                if (
                    _database_entry_status(session, entry_id)
                    == "POSTED"
                ):
                    raise ValueError(
                        "Lines of posted journal entries "
                        "cannot be modified or deleted."
                    )

    # Prevent adding lines to an already-posted journal entry.
    for obj in session.new:
        if isinstance(obj, JournalLine):
            if (
                _database_entry_status(session, obj.entry_id)
                == "POSTED"
            ):
                raise ValueError(
                    "Cannot add lines to a posted journal entry."
                )

    # Prevent deleting posted journal entries.
    for obj in session.deleted:
        if isinstance(obj, JournalEntry):
            if (
                _database_entry_status(session, obj.entry_id)
                == "POSTED"
            ):
                raise ValueError(
                    "Posted journal entries cannot be deleted."
                )

class Client(Base):
    __tablename__ = "clients"

    client_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    state_or_region: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(10))
    client_type: Mapped[str] = mapped_column(String(30), nullable=False)
    gst_registration: Mapped[str | None] = mapped_column(String(30))
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_behaviour: Mapped[str | None] = mapped_column(String(30))
    primary_service_line: Mapped[str | None] = mapped_column(
        ForeignKey("chart_of_accounts.account_code")
    )
    contact_email: Mapped[str | None] = mapped_column(String(200))
    onboarded_on: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[str] = mapped_column(String(1), nullable=False)


class Invoice(Base):
    __tablename__ = "invoices"

    invoice_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    invoice_number: Mapped[str] = mapped_column(
        String(50), nullable=False, unique=True
    )
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.client_id"), nullable=False
    )
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    service_line_account: Mapped[str] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    gst_rate_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False
    )
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=0
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    last_payment_date: Mapped[date | None] = mapped_column(Date)
    po_number: Mapped[str | None] = mapped_column(String(50))
    carried_in_from_prior_period: Mapped[str | None] = mapped_column(
        String(1)
    )
    created_by: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ledger_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id")
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    __table_args__ = (
        UniqueConstraint("invoice_id", "line_no"),
    )

    invoice_item_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.invoice_id"), nullable=False
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    revenue_account: Mapped[str] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=False
    )


class InvoicePayment(Base):
    __tablename__ = "invoice_payments"

    payment_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.invoice_id"), nullable=False
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_no: Mapped[str | None] = mapped_column(String(100))
    received_by: Mapped[str | None] = mapped_column(String(30))
    ledger_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id")
    )
class Vendor(Base):
    __tablename__ = "vendors"

    vendor_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    vendor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    primary_expense_account: Mapped[str] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=False
    )
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    city: Mapped[str | None] = mapped_column(String(100))
    gst_registration: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ExpenseBill(Base):
    __tablename__ = "expense_bills"

    __table_args__ = (
        UniqueConstraint("vendor_id", "bill_reference"),
    )

    expense_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    category_account: Mapped[str] = mapped_column(
        ForeignKey("chart_of_accounts.account_code"), nullable=False
    )
    vendor_id: Mapped[str] = mapped_column(
        ForeignKey("vendors.vendor_id"), nullable=False
    )
    bill_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    department_id: Mapped[str | None] = mapped_column(
        ForeignKey("departments.department_id")
    )
    amount_excl_gst: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    gst_rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    paid_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="SUBMITTED")
    payment_mode: Mapped[str | None] = mapped_column(String(30))
    submitted_by: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id")
    )
    approved_by: Mapped[str | None] = mapped_column(
        ForeignKey("employees.employee_id")
    )
    ledger_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id")
    )
    payment_ledger_entry_id: Mapped[str | None] = mapped_column(
        ForeignKey("journal_entries.entry_id")
    )

class TaxSlab(Base):
    __tablename__ = "tax_slabs"

    __table_args__ = (
        UniqueConstraint(
            "regime", "financial_year", "income_from", "effective_from"
        ),
        Index("ix_tax_slabs_lookup", "financial_year", "regime", "effective_from"),
    )

    slab_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    regime: Mapped[str] = mapped_column(String(10), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(10), nullable=False)
    income_from: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    income_to: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))


class TaxParameter(Base):
    __tablename__ = "tax_parameters"

    __table_args__ = (
        UniqueConstraint(
            "parameter", "financial_year", "regime", "effective_from"
        ),
        Index(
            "ix_tax_parameters_lookup",
            "financial_year", "regime", "effective_from"
        ),
    )

    parameter_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    parameter: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(10), nullable=False)
    regime: Mapped[str] = mapped_column(String(10), nullable=False, default="ALL")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))


class StatutoryRate(Base):
    __tablename__ = "statutory_rates"

    __table_args__ = (
        UniqueConstraint("parameter", "effective_from"),
        Index("ix_statutory_rates_lookup", "parameter", "effective_from"),
    )

    rate_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    parameter: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
