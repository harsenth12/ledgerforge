"""Seed the hosted demo with fictional records and sample tax rules."""

import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import settings
from app.database import Base, SessionLocal
from app.models import (
    ChartOfAccount,
    Department,
    Employee,
    EmployeeAssignment,
    Role,
    SalaryComponent,
    SalaryRevision,
    SalaryStructure,
    User,
)
from scripts import load_tax_rules


DEMO_EMPLOYEE_ID = "DEMO-001"
DEMO_DEPARTMENT_ID = "DEMO"
DEMO_ROLE_ID = "DEMO-ROLE"

SALARY_COMPONENTS = (
    ("SC-BASIC", "Basic Salary", Decimal("30000.00")),
    ("SC-HRA", "House Rent Allowance", Decimal("12000.00")),
    ("SC-CONV", "Conveyance Allowance", Decimal("1600.00")),
    ("SC-MED", "Medical Allowance", Decimal("1250.00")),
    ("SC-SPECIAL", "Special Allowance", Decimal("5000.00")),
)

PAYROLL_ACCOUNTS = (
    ("1001", "Demo bank", "ASSET", "DEBIT", "Balance Sheet"),
    ("1100", "Demo receivables", "ASSET", "DEBIT", "Balance Sheet"),
    ("2100", "Net salaries payable", "LIABILITY", "CREDIT", "Balance Sheet"),
    ("2110", "PF payable", "LIABILITY", "CREDIT", "Balance Sheet"),
    ("2120", "ESI payable", "LIABILITY", "CREDIT", "Balance Sheet"),
    ("2130", "TDS payable", "LIABILITY", "CREDIT", "Balance Sheet"),
    ("2140", "Professional tax payable", "LIABILITY", "CREDIT", "Balance Sheet"),
    ("5001", "Salary expense", "EXPENSE", "DEBIT", "Income Statement"),
    ("5002", "Overtime expense", "EXPENSE", "DEBIT", "Income Statement"),
    ("5003", "Variable pay expense", "EXPENSE", "DEBIT", "Income Statement"),
    ("5004", "Employer PF expense", "EXPENSE", "DEBIT", "Income Statement"),
    ("5005", "Employer ESI expense", "EXPENSE", "DEBIT", "Income Statement"),
)
SEED_MARKER = "synthetic-demo-v1"


def _required_bootstrap_credentials() -> tuple[str, str]:
    username = os.environ.get("BOOTSTRAP_ADMIN_USERNAME", "").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    if not username or not password:
        raise RuntimeError(
            "Set BOOTSTRAP_ADMIN_USERNAME and BOOTSTRAP_ADMIN_PASSWORD "
            "as service environment variables before seeding."
        )
    if len(password) < 12:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters.")
    if len(username) > 100:
        raise RuntimeError("BOOTSTRAP_ADMIN_USERNAME must be at most 100 characters.")
    return username, password


def _has_existing_business_data(db: Session) -> bool:
    excluded_tables = {"tax_slabs", "tax_parameters", "statutory_rates"}
    return any(
        db.execute(table.select().limit(1)).first() is not None
        for table in Base.metadata.sorted_tables
        if table.name not in excluded_tables
    )


def _validate_bootstrap_account(db: Session, username: str) -> None:
    account = db.query(User).filter_by(username=username).first()
    if (
        account is None
        or account.role.upper() not in {"ADMIN", "OWNER", "HR"}
        or account.employee_id != DEMO_EMPLOYEE_ID
    ):
        raise RuntimeError(
            "The configured bootstrap account must match the "
            "authorized demo owner account."
        )


def _seed_demo_records(db: Session) -> None:
    if _has_existing_business_data(db):
        raise RuntimeError(
            "Refusing to seed a non-empty database without the demo marker."
        )

    db.add(Department(
        department_id=DEMO_DEPARTMENT_ID,
        department_name="Demo Operations",
        cost_center="DEMO",
        description="Synthetic data for the hosted LedgerForge demo.",
    ))
    db.flush()

    db.add(Role(
        role_id=DEMO_ROLE_ID,
        department_id=DEMO_DEPARTMENT_ID,
        role_title="Demo Analyst",
        level=1,
        grade="Demo",
        band_min_annual=480000,
        band_mid_annual=598200,
        band_max_annual=720000,
        overtime_eligible="Y",
        band_year=2025,
    ))
    db.flush()

    db.add(Employee(
        employee_id=DEMO_EMPLOYEE_ID,
        first_name="Avery",
        last_name="Example",
        full_name="Avery Example",
        work_email="avery.example@example.invalid",
        gender=None,
        date_of_birth=None,
        hire_date=date(2024, 1, 1),
        exit_date=None,
        employment_status="Active",
        employment_type="Full-time",
        department_id=DEMO_DEPARTMENT_ID,
        role_id=DEMO_ROLE_ID,
        manager_id=None,
        work_location="Demo City",
        work_mode="Remote",
        highest_education=None,
        prior_experience_years=None,
        career_gap_months=None,
        commute_distance_km=None,
        pf_applicable="Y",
        esi_applicable="N",
        notice_period_days=30,
        resignation_date=None,
        exit_type=None,
        exit_reason=None,
        created_at=datetime(2024, 1, 1),
    ))
    db.flush()

    db.add(EmployeeAssignment(
        assignment_id="ASG-DEMO-001",
        employee_id=DEMO_EMPLOYEE_ID,
        effective_from=date(2024, 1, 1),
        effective_to=None,
        department_id=DEMO_DEPARTMENT_ID,
        role_id=DEMO_ROLE_ID,
        job_level=1,
        manager_id=None,
        change_reason="Synthetic demo record",
    ))

    db.add_all(
        SalaryComponent(
            component_id=component_id,
            component_name=component_name,
            component_type="EARNING",
            taxable="Y",
            calculation_rule=None,
            is_fixed="Y",
        )
        for component_id, component_name, _ in SALARY_COMPONENTS
    )
    db.flush()

    monthly_total = sum(
        (amount for _, _, amount in SALARY_COMPONENTS),
        Decimal("0.00"),
    )
    db.add(SalaryRevision(
        revision_id="SR-DEMO-001",
        employee_id=DEMO_EMPLOYEE_ID,
        effective_from=date(2024, 1, 1),
        revision_reason="Synthetic demo salary",
        previous_annual_fixed=None,
        new_annual_fixed=monthly_total * 12,
        pct_change=None,
        role_id_after=DEMO_ROLE_ID,
        approved_by=None,
        created_at=datetime(2024, 1, 1),
    ))
    db.flush()

    db.add_all(
        SalaryStructure(
            structure_id=f"SS-DEMO-{index:03d}",
            employee_id=DEMO_EMPLOYEE_ID,
            component_id=component_id,
            component_name=component_name,
            component_type="EARNING",
            monthly_amount=amount,
            effective_from=date(2024, 1, 1),
            effective_to=None,
            revision_id="SR-DEMO-001",
        )
        for index, (component_id, component_name, amount)
        in enumerate(SALARY_COMPONENTS, start=1)
    )

    db.add_all(
        ChartOfAccount(
            account_code=code,
            account_name=name,
            account_type=account_type,
            normal_balance=normal_balance,
            parent_code=None,
            is_group="N",
            statement=statement,
            is_active="Y",
        )
        for code, name, account_type, normal_balance, statement
        in PAYROLL_ACCOUNTS
    )


def main() -> None:
    username, password = _required_bootstrap_credentials()

    required_files = (
        "statutory_rates.csv",
        "tax_parameters.csv",
        "tax_slabs.csv",
    )
    missing = [
        filename
        for filename in required_files
        if not Path(settings.data_dir, filename).is_file()
    ]
    if missing:
        raise FileNotFoundError(
            f"Missing sample tax data files in DATA_DIR: {', '.join(missing)}"
        )

    with SessionLocal() as db:
        with db.begin():
            db.execute(text(
                "CREATE TABLE IF NOT EXISTS ledgerforge_demo_seed "
                "(seed_id VARCHAR(40) PRIMARY KEY)"
            ))
            seeded = db.execute(
                text(
                    "SELECT seed_id FROM ledgerforge_demo_seed "
                    "WHERE seed_id = :seed_id"
                ),
                {"seed_id": SEED_MARKER},
            ).scalar_one_or_none()
            if seeded:
                _validate_bootstrap_account(db, username)
            elif _has_existing_business_data(db):
                raise RuntimeError(
                    "Refusing to seed a non-empty database without the demo marker."
                )

    load_tax_rules.main()

    with SessionLocal() as db:
        with db.begin():
            db.execute(text(
                "CREATE TABLE IF NOT EXISTS ledgerforge_demo_seed "
                "(seed_id VARCHAR(40) PRIMARY KEY)"
            ))
            seeded = db.execute(
                text(
                    "SELECT seed_id FROM ledgerforge_demo_seed "
                    "WHERE seed_id = :seed_id"
                ),
                {"seed_id": SEED_MARKER},
            ).scalar_one_or_none()

            if seeded:
                _validate_bootstrap_account(db, username)
            else:
                if db.query(User).count():
                    raise RuntimeError(
                        "Refusing to seed a database that already has users."
                    )
                _seed_demo_records(db)
                db.add(User(
                    user_id="DEMO-OWNER",
                    username=username,
                    password_hash=hash_password(password),
                    role="OWNER",
                    employee_id=DEMO_EMPLOYEE_ID,
                    is_active=True,
                ))
                db.execute(
                    text(
                        "INSERT INTO ledgerforge_demo_seed (seed_id) "
                        "VALUES (:seed_id)"
                    ),
                    {"seed_id": SEED_MARKER},
                )

    print("Synthetic hosted demo seed completed.")


if __name__ == "__main__":
    main()
