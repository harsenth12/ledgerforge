
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.models import (
    Employee,
    PayrollRun,
    PayrollItem,
    SalaryStructure,
    Attendance,
    Role,
)
from app.services import payroll_run_service as service


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self.rows


@pytest.fixture
def payroll_context(monkeypatch):
    run = SimpleNamespace(
        run_id="UNIT-TEST-001",
        period_start=date(2026, 10, 1),
        period_end=date(2026, 10, 31),
        status="DRAFT",
        employees_paid=0,
        total_gross=Decimal("0"),
        total_deductions=Decimal("0"),
        total_net=Decimal("0"),
        total_employer_contributions=Decimal("0"),
        total_employer_cost=Decimal("0"),
    )

    employee = SimpleNamespace(
        employee_id="EMP-UNIT-001",
        employment_status="Active",
        role_id="ROLE-001",
        pf_applicable="Y",
        esi_applicable="Y",
    )

    role = SimpleNamespace(overtime_eligible="Y")

    salary_rows = [
        SimpleNamespace(
            employee_id="EMP-UNIT-001",
            component_type="EARNING",
            component_name=name,
            monthly_amount=Decimal(amount),
        )
        for name, amount in [
            ("Basic Salary", "15000"),
            ("House Rent Allowance", "7000"),
            ("Conveyance Allowance", "2000"),
            ("Medical Allowance", "1000"),
            ("Special Allowance", "5000"),
        ]
    ]

    attendance_rows = [
        SimpleNamespace(
            employee_id="EMP-UNIT-001",
            status="PRESENT",
            overtime_hours=Decimal("0"),
        )
    ]

    added_items = []

    db = MagicMock()

    def add_item(item):
        if isinstance(item, PayrollItem):
            added_items.append(item)

    db.add.side_effect = add_item

    def query_model(model):
        if model is Employee:
            return FakeQuery([employee])
        if model is SalaryStructure:
            return FakeQuery(salary_rows)
        if model is Attendance:
            return FakeQuery(attendance_rows)
        if model is PayrollItem:
            return FakeQuery(added_items)
        raise AssertionError(f"Unexpected query model: {model}")

    db.query.side_effect = query_model

    def get_model(model, key):
        if model is PayrollRun:
            return run
        if model is Role:
            return role
        return None

    db.get.side_effect = get_model

    rates = {
        "PF_EMPLOYEE_RATE": Decimal("12"),
        "PF_WAGE_CEILING": Decimal("15000"),
        "ESI_EMPLOYEE_RATE": Decimal("0.75"),
        "ESI_WAGE_LIMIT": Decimal("21000"),
        "PT_GROSS_THRESHOLD": Decimal("15000"),
        "PT_MONTHLY": Decimal("200"),
        "WORKING_HOURS_PER_MONTH": Decimal("208"),
        "OT_MULTIPLIER": Decimal("2"),
        "OT_MONTHLY_CAP_HOURS": Decimal("50"),
        "PF_EMPLOYER_RATE": Decimal("12"),
        "ESI_EMPLOYER_RATE": Decimal("3.25"),
    }

    result = {
        "basic": Decimal("15000"),
        "gross_pay": Decimal("30000"),
        "overtime_pay": Decimal("0"),
        "variable_pay": Decimal("0"),
        "pf_employee": Decimal("1800"),
        "esi_employee": Decimal("0"),
        "professional_tax": Decimal("200"),
        "total_deductions": Decimal("2000"),
    }

    monkeypatch.setattr(
        service, "load_statutory_rates", lambda: rates
    )
    monkeypatch.setattr(
        service,
        "summarize_attendance",
        lambda rows: {
            "lop_days": 0,
            "overtime_hours": Decimal("0"),
        },
    )
    monkeypatch.setattr(
        service, "calculate_employee_month", lambda **kwargs: result.copy()
    )
    monkeypatch.setattr(
        service,
        "calculate_monthly_tds",
        lambda **kwargs: Decimal("1000"),
    )

    return db, run, employee, salary_rows, added_items


def test_process_payroll_run_not_found(payroll_context):
    db, run, employee, salary_rows, added_items = payroll_context
    db.get.side_effect = lambda model, key: None

    with pytest.raises(ValueError, match="not found"):
        service.process_payroll_run(db, "MISSING-RUN")

    db.query.assert_not_called()


def test_process_payroll_run_requires_draft(payroll_context):
    db, run, employee, salary_rows, added_items = payroll_context
    run.status = "PROCESSED"

    with pytest.raises(ValueError, match="Only DRAFT"):
        service.process_payroll_run(db, run.run_id)

    db.query.assert_not_called()


def test_process_payroll_run_success(payroll_context):
    db, run, employee, salary_rows, added_items = payroll_context

    result = service.process_payroll_run(db, run.run_id)

    assert result.status == "PROCESSED"
    assert result.employees_paid == 1

    assert result.total_gross == Decimal("30000")
    assert result.total_deductions == Decimal("3000")
    assert result.total_net == Decimal("27000")

    assert result.total_employer_contributions == Decimal("2775.00")
    assert result.total_employer_cost == Decimal("32775.00")

    assert len(added_items) == 1
    assert added_items[0].employee_id == employee.employee_id
    assert added_items[0].tds == Decimal("1000")
    assert added_items[0].net_pay == Decimal("27000")

    assert db.flush.call_count == 2
    db.rollback.assert_not_called()


def test_process_skips_employee_without_earning_components(
    payroll_context,
):
    db, run, employee, salary_rows, added_items = payroll_context
    salary_rows.clear()

    result = service.process_payroll_run(db, run.run_id)

    assert result.status == "PROCESSED"
    assert result.employees_paid == 0
    assert added_items == []


def test_unsupported_earning_component_rolls_back(
    payroll_context,
):
    db, run, employee, salary_rows, added_items = payroll_context

    salary_rows.append(
        SimpleNamespace(
            employee_id="EMP-UNIT-001",
            component_type="EARNING",
            component_name="Unknown Allowance",
            monthly_amount=Decimal("1000"),
        )
    )

    with pytest.raises(
        ValueError,
        match="Unsupported earning component",
    ):
        service.process_payroll_run(db, run.run_id)

    db.rollback.assert_called_once()
