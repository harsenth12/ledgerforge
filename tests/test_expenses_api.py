
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db
from app.auth import get_current_user, require_owner_or_hr
from app.routers import expenses


@pytest.fixture
def expense_setup():
    db = MagicMock()
    user = {
        "employee_id": "EMP001",
        "user_id": "USER001",
        "role": "HR",
    }

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[require_owner_or_hr] = lambda: user

    client = TestClient(app)

    yield client, db, user

    app.dependency_overrides.clear()


def expense_payload():
    return {
        "expense_id": "EXP-TEST-001",
        "expense_date": "2026-11-01",
        "vendor_id": "VENDOR001",
        "bill_reference": "BILL-001",
        "description": "Office supplies",
        "category_account": "Office Expenses",
        "amount_excl_gst": "1000.00",
        "gst_rate_percent": "18",
        "gst_amount": "180.00",
        "due_date": "2026-11-30",
        "department_id": "DEPT001",
    }


def test_create_expense_success(expense_setup, monkeypatch):
    client, db, user = expense_setup
    expected = {"expense_id": "EXP-TEST-001", "status": "SUBMITTED"}

    monkeypatch.setattr(
        expenses, "submit_expense", MagicMock(return_value=expected)
    )

    response = client.post("/api/v1/expenses/", json=expense_payload())

    assert response.status_code == 200
    assert response.json()["expense_id"] == "EXP-TEST-001"
    expenses.submit_expense.assert_called_once()
    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(expected)


def test_create_expense_missing_employee(expense_setup):
    client, db, user = expense_setup
    user["employee_id"] = None

    response = client.post("/api/v1/expenses/", json=expense_payload())

    assert response.status_code == 403
    db.rollback.assert_called_once()


def test_create_expense_service_value_error(expense_setup, monkeypatch):
    client, db, user = expense_setup

    monkeypatch.setattr(
        expenses,
        "submit_expense",
        MagicMock(side_effect=ValueError("Invalid expense")),
    )

    response = client.post("/api/v1/expenses/", json=expense_payload())

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid expense"
    db.rollback.assert_called_once()


def test_create_expense_invalid_amount(expense_setup):
    client, db, user = expense_setup
    payload = expense_payload()
    payload["amount_excl_gst"] = "0"

    response = client.post("/api/v1/expenses/", json=payload)

    assert response.status_code == 422


def test_approve_expense_success(expense_setup, monkeypatch):
    client, db, user = expense_setup
    expected = {"expense_id": "EXP-TEST-001", "status": "APPROVED"}

    monkeypatch.setattr(
        expenses, "approve_expense", MagicMock(return_value=expected)
    )

    response = client.post(
        "/api/v1/expenses/EXP-TEST-001/approve"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    expenses.approve_expense.assert_called_once_with(
        db,
        "EXP-TEST-001",
        approved_by="EMP001",
        actor_user_id="USER001",
    )
    db.commit.assert_called_once()


def test_approve_expense_missing_employee(expense_setup):
    client, db, user = expense_setup
    user["employee_id"] = None

    response = client.post(
        "/api/v1/expenses/EXP-TEST-001/approve"
    )

    assert response.status_code == 403
    db.rollback.assert_called_once()


def test_approve_expense_value_error(expense_setup, monkeypatch):
    client, db, user = expense_setup

    monkeypatch.setattr(
        expenses,
        "approve_expense",
        MagicMock(side_effect=ValueError("Expense cannot be approved")),
    )

    response = client.post(
        "/api/v1/expenses/EXP-TEST-001/approve"
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Expense cannot be approved"
    db.rollback.assert_called_once()


def test_pay_expense_success(expense_setup, monkeypatch):
    client, db, user = expense_setup
    expected = {"expense_id": "EXP-TEST-001", "status": "PAID"}

    monkeypatch.setattr(
        expenses, "pay_expense", MagicMock(return_value=expected)
    )

    response = client.post(
        "/api/v1/expenses/EXP-TEST-001/pay",
        json={
            "payment_date": "2026-11-15",
            "payment_mode": "BANK_TRANSFER",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "PAID"
    expenses.pay_expense.assert_called_once_with(
        db,
        "EXP-TEST-001",
        payment_date=date(2026, 11, 15),
        payment_mode="BANK_TRANSFER",
        paid_by="USER001",
    )
    db.commit.assert_called_once()


def test_pay_expense_value_error(expense_setup, monkeypatch):
    client, db, user = expense_setup

    monkeypatch.setattr(
        expenses,
        "pay_expense",
        MagicMock(side_effect=ValueError("Expense is not approved")),
    )

    response = client.post(
        "/api/v1/expenses/EXP-TEST-001/pay",
        json={
            "payment_date": "2026-11-15",
            "payment_mode": "BANK_TRANSFER",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Expense is not approved"
    db.rollback.assert_called_once()


def test_spend_report_success(expense_setup, monkeypatch):
    client, db, user = expense_setup
    expected = [
        {
            "vendor_id": "VENDOR001",
            "month": "2026-11",
            "total_spend": 1180.00,
        }
    ]

    monkeypatch.setattr(
        expenses,
        "spend_report_by_vendor_and_month",
        MagicMock(return_value=expected),
    )

    response = client.get("/api/v1/expenses/spend-report")

    assert response.status_code == 200
    assert response.json()[0]["vendor_id"] == "VENDOR001"
    expenses.spend_report_by_vendor_and_month.assert_called_once_with(db)
