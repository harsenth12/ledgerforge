from datetime import date
from decimal import Decimal
from app.auth import get_current_user
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import (
    Department,
    Role,
    Employee,
    SalaryComponent,
    SalaryRevision,
    SalaryStructure,
)


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False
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
    db.add(Employee(
        employee_id="EMP-T001",
        first_name="Test",
        last_name="Employee",
        full_name="Test Employee",
        work_email="salary.test@example.com",
        hire_date=date(2026, 1, 10),
        employment_status="Active",
        employment_type="Full-time",
        department_id="D01",
        role_id="R01",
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
    
def add_salary_history(client):
    from app.database import get_db

    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)

    try:
        db.add(SalaryComponent(
            component_id="C01",
            component_name="Basic",
            component_type="Earning",
            taxable="Y",
            calculation_rule=None,
            is_fixed="Y",
        ))

        db.add_all([
            SalaryRevision(
                revision_id="REV-001",
                employee_id="EMP-T001",
                effective_from=date(2026, 1, 1),
                revision_reason="Initial salary",
                previous_annual_fixed=None,
                new_annual_fixed=Decimal("360000.00"),
                pct_change=None,
                role_id_after="R01",
            ),
            SalaryRevision(
                revision_id="REV-002",
                employee_id="EMP-T001",
                effective_from=date(2026, 4, 1),
                revision_reason="Annual raise",
                previous_annual_fixed=Decimal("360000.00"),
                new_annual_fixed=Decimal("420000.00"),
                pct_change=Decimal("16.67"),
                role_id_after="R01",
            ),
        ])

        db.add_all([
            SalaryStructure(
                structure_id="SS-001",
                employee_id="EMP-T001",
                component_id="C01",
                component_name="Basic",
                component_type="Earning",
                monthly_amount=Decimal("30000.00"),
                effective_from=date(2026, 1, 1),
                effective_to=date(2026, 3, 31),
                revision_id="REV-001",
            ),
            SalaryStructure(
                structure_id="SS-002",
                employee_id="EMP-T001",
                component_id="C01",
                component_name="Basic",
                component_type="Earning",
                monthly_amount=Decimal("35000.00"),
                effective_from=date(2026, 4, 1),
                effective_to=None,
                revision_id="REV-002",
            ),
        ])

        db.commit()
    finally:
        db.close()
        next(db_generator, None)


def test_salary_effective_date_boundaries(client):
    add_salary_history(client)

    before_raise = client.get(
        "/api/v1/employees/EMP-T001/salary",
        params={"as_of": "2026-03-31"},
    )
    raise_date = client.get(
        "/api/v1/employees/EMP-T001/salary",
        params={"as_of": "2026-04-01"},
    )

    assert before_raise.status_code == 200
    assert before_raise.json()["total_monthly_amount"] == 30000.0

    assert raise_date.status_code == 200
    assert raise_date.json()["total_monthly_amount"] == 35000.0


def test_salary_revision_history(client):
    add_salary_history(client)

    response = client.get("/api/v1/employees/EMP-T001/salary/revisions")

    assert response.status_code == 200
    revisions = response.json()
    assert len(revisions) == 2
    assert revisions[0]["revision_id"] == "REV-002"
    assert revisions[1]["revision_id"] == "REV-001"
def test_salary_missing_for_date_returns_empty_components(client):
    response = client.get(
        "/api/v1/employees/EMP-T001/salary",
        params={"as_of": "2025-12-31"},
    )

    assert response.status_code == 200
    assert response.json()["components"] == []
    assert response.json()["total_monthly_amount"] == 0
    
def test_overlapping_salary_component_returns_409(client):
    add_salary_history(client)

    from app.database import get_db

    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)

    try:
        db.add(SalaryStructure(
            structure_id="SS-003",
            employee_id="EMP-T001",
            component_id="C01",
            component_name="Basic",
            component_type="Earning",
            monthly_amount=Decimal("32000.00"),
            effective_from=date(2026, 3, 1),
            effective_to=date(2026, 3, 31),
            revision_id="REV-001",
        ))
        db.commit()
    finally:
        db.close()
        next(db_generator, None)

    response = client.get(
        "/api/v1/employees/EMP-T001/salary",
        params={"as_of": "2026-03-15"},
    )

    assert response.status_code == 409
    assert "Overlapping salary periods" in response.json()["detail"]