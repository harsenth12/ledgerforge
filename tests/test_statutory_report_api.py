import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import Base, get_db
from app.main import app


@pytest.fixture
def report_client():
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


def set_role(role):
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": f"USR-TEST-{role}",
        "role": role,
        "employee_id": None,
    }


@pytest.mark.parametrize(
    "endpoint",
    ["/api/v1/payroll/reports/pf", "/api/v1/payroll/reports/esi", "/api/v1/payroll/reports/tds"],
)
def test_statutory_reports_require_authentication(report_client, endpoint):
    response = report_client.get(
        endpoint,
        params={"start_date": "2099-10-01", "end_date": "2099-10-31"},
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    ["/api/v1/payroll/reports/pf", "/api/v1/payroll/reports/esi", "/api/v1/payroll/reports/tds"],
)
def test_hr_can_access_statutory_reports(report_client, endpoint):
    set_role("HR")

    response = report_client.get(
        endpoint,
        params={"start_date": "2099-10-01", "end_date": "2099-10-31"},
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "endpoint",
    ["/api/v1/payroll/reports/pf", "/api/v1/payroll/reports/esi", "/api/v1/payroll/reports/tds"],
)
def test_employee_cannot_access_statutory_reports(report_client, endpoint):
    set_role("EMPLOYEE")

    response = report_client.get(
        endpoint,
        params={"start_date": "2099-10-01", "end_date": "2099-10-31"},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    ["/api/v1/payroll/reports/pf", "/api/v1/payroll/reports/esi", "/api/v1/payroll/reports/tds"],
)
def test_statutory_reports_reject_invalid_date_range(report_client, endpoint):
    set_role("HR")

    response = report_client.get(
        endpoint,
        params={"start_date": "2099-10-31", "end_date": "2099-10-01"},
    )
    assert response.status_code == 400
