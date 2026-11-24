from decimal import Decimal
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.auth import get_current_user
from app.database import get_db
from app.routers import payslips as payslips_router
from app.services.payslip_service import (
    format_inr,
    money,
    generate_payslip_pdf,
)


@pytest.fixture
def client():
    previous = app.dependency_overrides.copy()
    db = MagicMock()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-ADMIN",
        "role": "ADMIN",
        "employee_id": "EMP-TEST-001",
    }

    try:
        with TestClient(app) as test_client:
            yield test_client, db
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def sample_payslip_data():
    return {
        "employee_name": "Test Employee",
        "employee_id": "EMP-TEST-001",
        "period_start": "01 Jan 2026",
        "period_end": "31 Jan 2026",
        "basic": 30000,
        "hra": 12000,
        "conveyance": 1600,
        "medical": 1250,
        "special_allowance": 5000,
        "overtime_pay": 500,
        "variable_pay": 1000,
        "gross_pay": 51350,
        "pf_employee": 3600,
        "esi_employee": 0,
        "professional_tax": 200,
        "tds": 1000,
        "other_deductions": 0,
        "total_deductions": 4800,
        "net_pay": 46550,
    }


def setup_payroll_records(db, status="PAID"):
    employee = SimpleNamespace(
        employee_id="EMP-TEST-001",
        full_name="Test Employee",
    )

    run = SimpleNamespace(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        status=status,
    )

    item = SimpleNamespace(**{
        key: value
        for key, value in sample_payslip_data().items()
        if key not in {
            "employee_name",
            "employee_id",
            "period_start",
            "period_end",
        }
    })

    db.get.side_effect = [employee, run]
    db.query.return_value.filter_by.return_value.first.return_value = item


# --------------------------------------------------
# MONEY AND CURRENCY FORMATTING
# --------------------------------------------------

def test_money_rounds_to_two_decimal_places():
    assert money("123.456") == Decimal("123.46")


def test_money_handles_none():
    assert money(None) == 0


def test_money_rounds_half_up():
    assert money("100.125") == Decimal("100.13")


def test_format_inr_basic_amount():
    assert format_inr(1000) == "₹1,000.00"


def test_format_inr_indian_grouping():
    assert format_inr(1234567.89) == "₹12,34,567.89"


def test_format_inr_negative_amount():
    assert format_inr(-1234.50) == "-₹1,234.50"


# --------------------------------------------------
# PDF GENERATION
# --------------------------------------------------

def test_generate_payslip_pdf_success():
    pdf = generate_payslip_pdf(sample_payslip_data())

    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_generate_payslip_pdf_missing_required_field():
    data = sample_payslip_data()
    del data["employee_name"]

    with pytest.raises(KeyError):
        generate_payslip_pdf(data)


# --------------------------------------------------
# PAYSLIP API SUCCESS
# --------------------------------------------------

def test_get_payslip_success(client, monkeypatch):
    test_client, db = client
    setup_payroll_records(db)

    monkeypatch.setattr(
        payslips_router,
        "generate_payslip_pdf",
        lambda data: b"%PDF-test-content",
    )

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/PR-TEST-001"
    )

    assert response.status_code == 200
    assert response.content == b"%PDF-test-content"
    assert response.headers["content-type"] == "application/pdf"
    assert "payslip_EMP-TEST-001_PR-TEST-001" in (
        response.headers["content-disposition"]
    )


# --------------------------------------------------
# PAYSLIP API NOT FOUND
# --------------------------------------------------

def test_payslip_employee_not_found(client):
    test_client, db = client
    db.get.return_value = None

    response = test_client.get(
        "/api/v1/payslips/UNKNOWN-EMP/PR-TEST-001"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Employee not found"


def test_payslip_payroll_run_not_found(client):
    test_client, db = client

    employee = SimpleNamespace(
        employee_id="EMP-TEST-001",
        full_name="Test Employee",
    )

    db.get.side_effect = [employee, None]

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/UNKNOWN-RUN"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Payroll run not found"


def test_payslip_item_not_found(client):
    test_client, db = client

    employee = SimpleNamespace(
        employee_id="EMP-TEST-001",
        full_name="Test Employee",
    )

    run = SimpleNamespace(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        status="PAID",
    )

    db.get.side_effect = [employee, run]
    db.query.return_value.filter_by.return_value.first.return_value = None

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/PR-TEST-001"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Payslip not found"


# --------------------------------------------------
# PAYROLL STATUS VALIDATION
# --------------------------------------------------

@pytest.mark.parametrize(
    "status",
    ["CALCULATED", "PROCESSED", "POSTED - PAYMENT PENDING"],
)
def test_payslip_unavailable_for_unapproved_payroll_runs(
    client, status
):
    test_client, db = client
    setup_payroll_records(db, status=status)

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/PR-TEST-001"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Payslips are available only for approved or paid payroll runs."
    )


# --------------------------------------------------
# EMPLOYEE AUTHORIZATION
# --------------------------------------------------

def test_employee_can_access_own_payslip(client, monkeypatch):
    test_client, db = client
    setup_payroll_records(db)

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-EMPLOYEE",
        "role": "EMPLOYEE",
        "employee_id": "EMP-TEST-001",
    }

    monkeypatch.setattr(
        payslips_router,
        "generate_payslip_pdf",
        lambda data: b"%PDF-test-content",
    )

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/PR-TEST-001"
    )

    assert response.status_code == 200


def test_employee_cannot_access_another_employee_payslip(client):
    test_client, _ = client

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-EMPLOYEE",
        "role": "EMPLOYEE",
        "employee_id": "EMP-TEST-001",
    }

    response = test_client.get(
        "/api/v1/payslips/EMP-OTHER-001/PR-TEST-001"
    )

    assert response.status_code == 403


def test_unauthorized_role_cannot_access_payslip(client):
    test_client, _ = client

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST",
        "role": "MANAGER",
        "employee_id": "EMP-TEST-001",
    }

    response = test_client.get(
        "/api/v1/payslips/EMP-TEST-001/PR-TEST-001"
    )

    assert response.status_code == 403
