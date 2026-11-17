
from fastapi.testclient import TestClient

from app.main import app
from app.auth import get_current_user

client = TestClient(app)


def run_as_admin():
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-ADMIN",
        "role": "ADMIN",
        "employee_id": None,
    }


def test_monthly_attendance_endpoint_returns_summary():
    run_as_admin()
    try:
        response = client.get(
            "/api/v1/employees/EMP-0002/attendance/monthly",
            params={"month": "2025-04-01"},
        )

        assert response.status_code == 200

        data = response.json()
        assert data["employee_id"] == "EMP-0002"
        assert data["month"] == "2025-04"
        assert data["days_present"] == 2
        assert data["days_wfh"] == 18
        assert data["days_absent"] == 0
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_monthly_attendance_returns_404_for_unknown_employee():
    run_as_admin()
    try:
        response = client.get(
            "/api/v1/employees/UNKNOWN-EMPLOYEE/attendance/monthly",
            params={"month": "2025-04-01"},
        )
        assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_monthly_attendance_rejects_invalid_month():
    run_as_admin()
    try:
        response = client.get(
            "/api/v1/employees/EMP-0002/attendance/monthly",
            params={"month": "invalid-date"},
        )
        assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_current_user, None)
