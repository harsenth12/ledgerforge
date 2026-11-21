from app.auth import get_current_user
from datetime import date
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db
from app.routers import financial_reports


@pytest.fixture
def report_setup():
    db = MagicMock()
    user = {
        "user_id": "USER001",
        "employee_id": "EMP001",
        "role": "ADMIN",
    }

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user

    client = TestClient(app)
    yield client, db

    app.dependency_overrides.clear()

def test_trial_balance_success(report_setup, monkeypatch):
    client, db = report_setup
    expected = {"total_debit": 10000, "total_credit": 10000}

    mock = MagicMock(return_value=expected)
    monkeypatch.setattr(financial_reports, "trial_balance", mock)

    response = client.get(
        "/api/v1/reports/trial-balance",
        params={
            "start_date": "2026-04-01",
            "end_date": "2026-11-15",
        },
    )

    assert response.status_code == 200
    assert response.json() == expected
    mock.assert_called_once_with(
        db, date(2026, 4, 1), date(2026, 11, 15)
    )


def test_trial_balance_invalid_date_range(report_setup):
    client, db = report_setup

    response = client.get(
        "/api/v1/reports/trial-balance",
        params={
            "start_date": "2026-11-15",
            "end_date": "2026-04-01",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Start date must be before end date"
    )


def test_profit_and_loss_success(report_setup, monkeypatch):
    client, db = report_setup
    expected = {"revenue": 50000, "expenses": 30000, "net_profit": 20000}

    mock = MagicMock(return_value=expected)
    monkeypatch.setattr(financial_reports, "profit_and_loss", mock)

    response = client.get(
        "/api/v1/reports/profit-loss",
        params={
            "start_date": "2026-04-01",
            "end_date": "2026-11-15",
        },
    )

    assert response.status_code == 200
    assert response.json() == expected
    mock.assert_called_once_with(
        db, date(2026, 4, 1), date(2026, 11, 15)
    )


def test_profit_and_loss_invalid_date_range(report_setup):
    client, db = report_setup

    response = client.get(
        "/api/v1/reports/profit-loss",
        params={
            "start_date": "2026-11-15",
            "end_date": "2026-04-01",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Start date must be before end date"
    )


def test_balance_sheet_success(report_setup, monkeypatch):
    client, db = report_setup
    expected = {
        "total_assets": 100000,
        "total_liabilities": 40000,
        "equity": 60000,
    }

    mock = MagicMock(return_value=expected)
    monkeypatch.setattr(financial_reports, "balance_sheet", mock)

    response = client.get(
        "/api/v1/reports/balance-sheet",
        params={
            "as_of_date": "2026-11-15",
            "financial_year_start": "2026-04-01",
        },
    )

    assert response.status_code == 200
    assert response.json() == expected
    mock.assert_called_once_with(
        db, date(2026, 11, 15), date(2026, 4, 1)
    )


def test_balance_sheet_invalid_financial_year(report_setup):
    client, db = report_setup

    response = client.get(
        "/api/v1/reports/balance-sheet",
        params={
            "as_of_date": "2026-04-01",
            "financial_year_start": "2026-11-15",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Financial year start cannot be after report date"
    )

def test_trial_balance_csv_export(report_setup, monkeypatch):
    client, db = report_setup
    report = [
        {
            "account_code": "1000",
            "account_name": "Cash",
            "debit": 1000,
            "credit": 0,
        }
    ]
    monkeypatch.setattr(
        financial_reports, "trial_balance", MagicMock(return_value=report)
    )

    response = client.get(
        "/api/v1/reports/trial-balance/export",
        params={
            "start_date": "2026-04-01",
            "end_date": "2026-11-15",
            "format": "csv",
        },
    )

    assert response.status_code == 200
    assert "account_code" in response.text
    assert "1000" in response.text
    assert "Cash" in response.text
    assert "attachment;" in response.headers["content-disposition"]


def test_profit_loss_csv_export(report_setup, monkeypatch):
    client, db = report_setup
    report = {
        "accounts": [
            {
                "account_code": "4000",
                "account_name": "Sales",
                "account_type": "REVENUE",
                "amount": 5000,
            }
        ],
        "revenue": 5000,
        "expenses": 2000,
        "profit": 3000,
    }
    monkeypatch.setattr(
        financial_reports, "profit_and_loss", MagicMock(return_value=report)
    )

    response = client.get(
        "/api/v1/reports/profit-loss/export",
        params={
            "start_date": "2026-04-01",
            "end_date": "2026-11-15",
            "format": "csv",
        },
    )

    assert response.status_code == 200
    assert "Sales" in response.text
    assert "Revenue" in response.text
    assert "Profit" in response.text


def test_balance_sheet_csv_export(report_setup, monkeypatch):
    client, db = report_setup
    report = {
        "accounts": [
            {
                "account_code": "1000",
                "account_name": "Cash",
                "account_type": "ASSET",
                "balance": 10000,
            }
        ],
        "assets": 10000,
        "liabilities": 3000,
        "equity": 7000,
        "current_profit": 0,
        "liabilities_and_equity": 10000,
        "difference": 0,
        "balanced": True,
    }
    monkeypatch.setattr(
        financial_reports, "balance_sheet", MagicMock(return_value=report)
    )

    response = client.get(
        "/api/v1/reports/balance-sheet/export",
        params={
            "as_of_date": "2026-11-15",
            "financial_year_start": "2026-04-01",
            "format": "csv",
        },
    )

    assert response.status_code == 200
    assert "Cash" in response.text
    assert "Assets" in response.text
    assert "Liabilities" in response.text
