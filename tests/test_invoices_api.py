
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db
from app.auth import get_current_user
from app.routers import invoices


@pytest.fixture
def invoice_setup():
    db = MagicMock()
    user = {
        "user_id": "USER001",
        "employee_id": "EMP001",
        "role": "ADMIN",
    }

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user

    client = TestClient(app)
    yield client, db, user

    app.dependency_overrides.clear()


def test_receivables_success(invoice_setup, monkeypatch):
    client, db, user = invoice_setup

    expected = [
        {
            "invoice_id": "INV-001",
            "customer": "ABC Company",
            "amount": 25000,
        }
    ]

    mock = MagicMock(return_value=expected)
    monkeypatch.setattr(invoices, "receivables_list", mock)

    response = client.get("/api/v1/invoices/receivables")

    assert response.status_code == 200
    assert response.json() == expected
    mock.assert_called_once_with(db)


def test_receivables_service_exception(invoice_setup, monkeypatch):
    client, db, user = invoice_setup

    mock = MagicMock(
        side_effect=Exception("Database unavailable")
    )
    monkeypatch.setattr(invoices, "receivables_list", mock)

    response = client.get("/api/v1/invoices/receivables")

    assert response.status_code == 500
    assert response.json()["detail"] == "Database unavailable"


def test_receivables_employee_forbidden(invoice_setup, monkeypatch):
    client, db, user = invoice_setup
    user["role"] = "EMPLOYEE"

    mock = MagicMock()
    monkeypatch.setattr(invoices, "receivables_list", mock)

    response = client.get("/api/v1/invoices/receivables")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this resource."
    )
    mock.assert_not_called()
