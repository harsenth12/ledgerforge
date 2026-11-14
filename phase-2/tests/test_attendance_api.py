
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_monthly_attendance_endpoint_returns_summary():
    response = client.get(
        "/employees/EMP-0002/attendance/monthly",
        params={"month": "2025-04-01"},
    )

    assert response.status_code == 200

    data = response.json()
    assert data["employee_id"] == "EMP-0002"
    assert data["month"] == "2025-04"
    assert data["days_present"] == 2
    assert data["days_wfh"] == 18
    assert data["days_absent"] == 0


def test_monthly_attendance_returns_404_for_unknown_employee():
    response = client.get(
        "/employees/UNKNOWN-EMPLOYEE/attendance/monthly",
        params={"month": "2025-04-01"},
    )

    assert response.status_code == 404


def test_monthly_attendance_rejects_invalid_month():
    response = client.get(
        "/employees/EMP-0002/attendance/monthly",
        params={"month": "invalid-date"},
    )

    assert response.status_code == 422
