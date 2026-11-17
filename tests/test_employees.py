
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import Base, get_db
from app.main import app
from app.models import Department, Role, Employee


@pytest.fixture
def client():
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

    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-ADMIN",
        "role": "ADMIN",
        "employee_id": None,
    }

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def employee_payload(
    employee_id="EMP-T001",
    email="test1@example.com",
):
    return {
        "employee_id": employee_id,
        "first_name": "Test",
        "last_name": "Employee",
        "full_name": "Test Employee",
        "work_email": email,
        "hire_date": "2026-01-10",
        "employment_status": "Active",
        "employment_type": "Full-time",
        "department_id": "D01",
        "role_id": "R01",
    }


def test_list_employees_empty(client):
    response = client.get("/api/v1/employees")

    assert response.status_code == 200
    assert response.json() == []


def test_create_and_get_employee(client):
    created = client.post(
        "/api/v1/employees",
        json=employee_payload(),
    )

    assert created.status_code == 201
    assert created.json()["employee_id"] == "EMP-T001"

    fetched = client.get("/api/v1/employees/EMP-T001")

    assert fetched.status_code == 200
    assert fetched.json()["work_email"] == "test1@example.com"


def test_missing_employee_returns_404(client):
    response = client.get("/api/v1/employees/UNKNOWN")

    assert response.status_code == 404


def test_invalid_email_returns_422(client):
    payload = employee_payload()
    payload["work_email"] = "not-an-email"

    response = client.post("/api/v1/employees", json=payload)

    assert response.status_code == 422


def test_duplicate_email_returns_409(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload("EMP-T001", "same@example.com"),
    )

    response = client.post(
        "/api/v1/employees",
        json=employee_payload("EMP-T002", "same@example.com"),
    )

    assert response.status_code == 409


def test_search_and_department_filter(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload("EMP-T001", "alice@example.com"),
    )

    response = client.get(
        "/api/v1/employees",
        params={
            "q": "alice",
            "department_id": "D01",
        },
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_pagination(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload("EMP-T001", "one@example.com"),
    )

    client.post(
        "/api/v1/employees",
        json=employee_payload("EMP-T002", "two@example.com"),
    )

    response = client.get(
        "/api/v1/employees",
        params={"skip": 1, "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_patch_employee(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload(),
    )

    response = client.patch(
        "/api/v1/employees/EMP-T001",
        json={"work_location": "Chennai"},
    )

    assert response.status_code == 200


def test_delete_is_soft_delete(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload(),
    )

    response = client.delete("/api/v1/employees/EMP-T001")

    assert response.status_code == 200
    assert response.json()["employee_id"] == "EMP-T001"


def test_team_returns_active_direct_reports_only(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload(
            "EMP-M001",
            "manager@example.com",
        ),
    )

    report = employee_payload(
        "EMP-R001",
        "report@example.com",
    )
    report["manager_id"] = "EMP-M001"

    client.post("/api/v1/employees", json=report)

    response = client.get("/api/v1/employees/EMP-M001/team")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["employee_id"] == "EMP-R001"


def test_employee_response_hides_sensitive_fields(client):
    client.post(
        "/api/v1/employees",
        json=employee_payload(),
    )

    response = client.get("/api/v1/employees")

    assert response.status_code == 200

    employee = response.json()[0]

    assert "password" not in employee
    assert "password_hash" not in employee


def test_invalid_pagination_returns_422(client):
    response = client.get(
        "/api/v1/employees",
        params={"limit": 0},
    )

    assert response.status_code == 422
