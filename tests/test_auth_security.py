import pytest
from fastapi.testclient import TestClient
from app.auth import get_current_user
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/employees",
        "/api/v1/departments",
        "/api/v1/employees/EMP-0002/salary",
        "/api/v1/employees/EMP-0002/attendance/monthly",
        "/api/v1/payslips/EMP-0002/1",
    ],
)
def test_business_routes_require_authentication(endpoint):
    response = client.get(endpoint)
    assert response.status_code == 401
    
@pytest.mark.parametrize("role", ["ADMIN", "OWNER", "HR"])
def test_staff_roles_can_access_departments(role):
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": f"USR-TEST-{role}",
        "role": role,
        "employee_id": None,
    }

    try:
        response = client.get("/api/v1/departments")
        assert response.status_code == 200
    finally:
        app.dependency_overrides.pop(get_current_user, None)

def test_employee_cannot_access_another_employees_payslip():
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-EMPLOYEE",
        "role": "EMPLOYEE",
        "employee_id": "EMP-0001",
    }

    try:
        response = client.get("/api/v1/payslips/EMP-0002/1")
        assert response.status_code == 403
        assert response.json()["detail"] == (
            "You can only access your own payslips."
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
