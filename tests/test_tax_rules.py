from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import Base, get_db
from app.main import app
from app.models import TaxParameter, TaxSlab


@pytest.fixture
def tax_client():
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
    db.add(
        TaxParameter(
            parameter_id="TP-OLD-STD",
            parameter="standard_deduction",
            value=75000,
            financial_year="2026-2027",
            regime="ALL",
            effective_from=date(2026, 4, 1),
            effective_to=None,
        )
    )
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
        yield client, TestingSessionLocal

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


def test_tax_rules_require_authentication(tax_client):
    client, _ = tax_client
    response = client.get("/api/v1/tax-rules/slabs")
    assert response.status_code == 401


def test_employee_cannot_create_tax_slab(tax_client):
    client, _ = tax_client
    set_role("EMPLOYEE")

    response = client.post(
        "/api/v1/tax-rules/slabs",
        json={
            "slab_id": "TEST-SLAB-EMP",
            "regime": "NEW",
            "financial_year": "2026-2027",
            "income_from": 0,
            "income_to": 400000,
            "rate_percent": 0,
            "effective_from": "2026-04-01",
        },
    )

    assert response.status_code == 403


def test_admin_can_create_tax_slab(tax_client):
    client, _ = tax_client
    set_role("ADMIN")

    response = client.post(
        "/api/v1/tax-rules/slabs",
        json={
            "slab_id": "TEST-SLAB-ADMIN",
            "regime": "NEW",
            "financial_year": "2026-2027",
            "income_from": 0,
            "income_to": 400000,
            "rate_percent": 0,
            "effective_from": "2026-04-01",
        },
    )

    assert response.status_code == 201
    assert response.json()["slab_id"] == "TEST-SLAB-ADMIN"


def test_admin_parameter_update_preserves_previous_version(tax_client):
    client, session_factory = tax_client
    set_role("ADMIN")

    response = client.put(
        "/api/v1/tax-rules/parameters",
        json={
            "parameter": "standard_deduction",
            "value": 80000,
            "financial_year": "2026-2027",
            "regime": "ALL",
            "effective_from": "2026-07-01",
            "note": "Test version",
        },
    )

    assert response.status_code == 201

    with session_factory() as db:
        old_rule = db.get(TaxParameter, "TP-OLD-STD")
        assert old_rule.value == 75000
        assert old_rule.effective_from == date(2026, 4, 1)
        assert old_rule.effective_to == date(2026, 6, 30)

        new_rule = db.get(TaxParameter, response.json()["parameter_id"])
        assert new_rule.value == 80000
        assert new_rule.effective_from == date(2026, 7, 1)
        assert new_rule.effective_to is None

def test_admin_can_replace_tax_slab_schedule_and_preserve_history(tax_client):
    client, session_factory = tax_client
    set_role("ADMIN")

    from app.models import TaxSlab

    with session_factory() as db:
        db.add_all([
            TaxSlab(
                slab_id="OLD-SLAB-1",
                regime="NEW",
                financial_year="2026-2027",
                income_from=0,
                income_to=400000,
                rate_percent=0,
                effective_from=date(2026, 4, 1),
                effective_to=None,
            ),
            TaxSlab(
                slab_id="OLD-SLAB-2",
                regime="NEW",
                financial_year="2026-2027",
                income_from=400000,
                income_to=None,
                rate_percent=5,
                effective_from=date(2026, 4, 1),
                effective_to=None,
            ),
        ])
        db.commit()

    response = client.put(
        "/api/v1/tax-rules/slabs/schedule",
        json={
            "regime": "NEW",
            "financial_year": "2026-2027",
            "effective_from": "2026-07-01",
            "note": "Test revised schedule",
            "slabs": [
                {"income_from": 0, "income_to": 500000, "rate_percent": 0},
                {"income_from": 500000, "income_to": None, "rate_percent": 10},
            ],
        },
    )

    assert response.status_code == 201
    assert response.json()["slab_count"] == 2

    with session_factory() as db:
        old_slabs = db.query(TaxSlab).filter(
            TaxSlab.slab_id.in_(["OLD-SLAB-1", "OLD-SLAB-2"])
        ).all()

        assert len(old_slabs) == 2
        assert all(row.effective_to == date(2026, 6, 30) for row in old_slabs)
        assert old_slabs[0].rate_percent == 0
        assert old_slabs[1].rate_percent == 5

        new_slabs = db.query(TaxSlab).filter(
            TaxSlab.effective_from == date(2026, 7, 1)
        ).all()

        assert len(new_slabs) == 2


def test_employee_cannot_replace_tax_slab_schedule(tax_client):
    client, _ = tax_client
    set_role("EMPLOYEE")

    response = client.put(
        "/api/v1/tax-rules/slabs/schedule",
        json={
            "regime": "NEW",
            "financial_year": "2026-2027",
            "effective_from": "2026-07-01",
            "slabs": [
                {"income_from": 0, "income_to": None, "rate_percent": 10}
            ],
        },
    )

    assert response.status_code == 403


def test_tax_slab_schedule_rejects_income_gaps(tax_client):
    client, _ = tax_client
    set_role("ADMIN")

    response = client.put(
        "/api/v1/tax-rules/slabs/schedule",
        json={
            "regime": "NEW",
            "financial_year": "2026-2027",
            "effective_from": "2026-07-01",
            "slabs": [
                {"income_from": 0, "income_to": 400000, "rate_percent": 0},
                {"income_from": 500000, "income_to": None, "rate_percent": 10},
            ],
        },
    )

    assert response.status_code == 422


from decimal import Decimal
from app.services.tax_service import calculate_monthly_tds


def test_tax_change_affects_future_period_not_historical_period(tax_client):
    client, session_factory = tax_client
    set_role("ADMIN")

    with session_factory() as db:
        db.add_all([
            TaxParameter(
                parameter_id="TP-REBATE-TEST",
                parameter="rebate_threshold_taxable",
                value=0,
                financial_year="2026-2027",
                regime="NEW",
                effective_from=date(2026, 4, 1),
            ),
            TaxParameter(
                parameter_id="TP-CESS-TEST",
                parameter="health_education_cess_percent",
                value=4,
                financial_year="2026-2027",
                regime="NEW",
                effective_from=date(2026, 4, 1),
            ),
            TaxSlab(
                slab_id="DEMO-OLD-1",
                regime="NEW",
                financial_year="2026-2027",
                income_from=0,
                income_to=400000,
                rate_percent=0,
                effective_from=date(2026, 4, 1),
            ),
            TaxSlab(
                slab_id="DEMO-OLD-2",
                regime="NEW",
                financial_year="2026-2027",
                income_from=400000,
                income_to=None,
                rate_percent=5,
                effective_from=date(2026, 4, 1),
            ),
        ])
        db.commit()

    annual_gross = Decimal("1000000.00")

    with session_factory() as db:
        historical_tds_before = calculate_monthly_tds(
            db, annual_gross, "2026-2027", date(2026, 6, 30)
        )

    response = client.put(
        "/api/v1/tax-rules/slabs/schedule",
        json={
            "regime": "NEW",
            "financial_year": "2026-2027",
            "effective_from": "2026-07-01",
            "note": "TDS change demonstration",
            "slabs": [
                {"income_from": 0, "income_to": 500000, "rate_percent": 0},
                {"income_from": 500000, "income_to": None, "rate_percent": 10},
            ],
        },
    )

    assert response.status_code == 201

    with session_factory() as db:
        historical_tds_after = calculate_monthly_tds(
            db, annual_gross, "2026-2027", date(2026, 6, 30)
        )
        future_tds = calculate_monthly_tds(
            db, annual_gross, "2026-2027", date(2026, 7, 31)
        )

    assert historical_tds_before == historical_tds_after
    assert future_tds != historical_tds_before
