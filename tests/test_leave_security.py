
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import Base, get_db
from app.main import app
from app.models import (
    Department,
    Employee,
    LeaveBalance,
    LeaveType,
    Role,
)


@pytest.fixture
def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    db.add(Department(
        department_id="D01",
        department_name="Engineering",
        cost_center="CC01",
        description="Test department",
    ))

    db.add(Role(
        role_id="R01",
        department_id="D01",
        role_title="Developer",
        level=1,
        grade="G1",
        band_min_annual=300000,
        band_mid_annual=500000,
        band_max_annual=700000,
        overtime_eligible="N",
        band_year=2026,
    ))

    for employee_id in ["EMP-T001", "EMP-T002"]:
        db.add(Employee(
            employee_id=employee_id,
            first_name="Test",
            last_name="User",
            full_name="Test User",
            work_email=f"{employee_id.lower()}@example.com",
            hire_date=date(2025, 1, 1),
            employment_status="Active",
            employment_type="Full-time",
            department_id="D01",
            role_id="R01",
        ))

    db.add(LeaveType(
        leave_type_code="CL",
        leave_type_name="Casual Leave",
        pay_type="Paid",
        annual_quota_days=12,
        prorated_for_joiners="Y",
        carry_forward_allowed="N",
        max_carry_forward_days=0,
        policy_note="Test",
    ))

    db.add(LeaveBalance(
        employee_id="EMP-T001",
        as_of_date=date(2027, 4, 1),
        financial_year="2027-2028",
        cl_entitlement=5,
        cl_used=0,
        cl_balance=5,
        sl_entitlement=5,
        sl_used=0,
        sl_balance=5,
        el_used_fy=0,
        el_balance=10,
        pending_days=0,
    ))

    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def set_user(role, employee_id=None):
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": f"USR-{role}",
        "role": role,
        "employee_id": employee_id,
    }


def test_employee_cannot_apply_leave_for_another_employee(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        response = setup_client.post(
            "/api/v1/employees/EMP-T002/leave-requests",
            json={
                "leave_type_code": "CL",
                "start_date": "2027-04-05",
                "end_date": "2027-04-05",
                "reason": "Personal work",
            },
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_employee_cannot_view_another_employees_leave(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        response = setup_client.get(
            "/api/v1/employees/EMP-T002/leave-requests"
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_employee_cannot_decide_leave(setup_client, action):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        response = setup_client.post(
            f"/api/v1/leave-requests/LR-NOT-FOUND/{action}"
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_employee_can_apply_for_own_leave(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        response = setup_client.post(
            "/api/v1/employees/EMP-T001/leave-requests",
            json={
                "leave_type_code": "CL",
                "start_date": "2027-04-05",
                "end_date": "2027-04-05",
                "reason": "Personal work",
            },
        )
        assert response.status_code == 201
        assert response.json()["employee_id"] == "EMP-T001"
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_employee_cannot_approve_without_authentication(setup_client):
    response = setup_client.post(
        "/api/v1/leave-requests/LR-NOT-FOUND/approve"
    )
    assert response.status_code == 401
def test_hr_can_approve_employee_leave(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    apply_response = setup_client.post(
        "/api/v1/employees/EMP-T001/leave-requests",
        json={
            "leave_type_code": "CL",
            "start_date": "2027-04-05",
            "end_date": "2027-04-05",
            "reason": "Personal work",
        },
    )

    assert apply_response.status_code == 201

    # Inspect the actual API response
    leave_data = apply_response.json()
    print("LEAVE RESPONSE:", leave_data)

    # Get the request ID using the actual response field
    request_id = (
        leave_data.get("leave_request_id")
        or leave_data.get("id")
        or leave_data.get("request_id")
    )

    assert request_id is not None, f"Request ID not found: {leave_data}"

    # HR approves the leave
    set_user("HR", "EMP-T002")

    try:
        response = setup_client.post(
            f"/api/v1/leave-requests/{request_id}/approve"
        )

        assert response.status_code == 200, response.text
        assert response.json()["status"] == "Approved"
        assert response.json()["approver_id"] == "EMP-T002"

    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_leave_requests_pagination(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        for start_date in ["2027-04-05", "2027-04-06"]:
            response = setup_client.post(
                "/api/v1/employees/EMP-T001/leave-requests",
                json={
                    "leave_type_code": "CL",
                    "start_date": start_date,
                    "end_date": start_date,
                    "reason": "Pagination test",
                },
            )
            assert response.status_code == 201, response.text

        response = setup_client.get(
            "/api/v1/employees/EMP-T001/leave-requests?skip=1&limit=1"
        )

        assert response.status_code == 200
        assert len(response.json()) == 1

    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_leave_requests_invalid_pagination_limit(setup_client):
    set_user("EMPLOYEE", "EMP-T001")

    try:
        response = setup_client.get(
            "/api/v1/employees/EMP-T001/leave-requests?limit=0"
        )
        assert response.status_code == 422

    finally:
        app.dependency_overrides.pop(get_current_user, None)
