
from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import (
    Department,
    Employee,
    Holiday,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
    Role,
)
from app.services.leave_service import (
    apply_leave,
    decide_leave,
    working_days,
)


@pytest.fixture
def db():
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

    session = TestingSessionLocal()

    session.add(
        Department(
            department_id="D01",
            department_name="Engineering",
            cost_center="CC01",
            description="Test department",
        )
    )
    session.add(
        Role(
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
        )
    )

    for employee_id, first_name in [
        ("EMP-T001", "Test"),
        ("EMP-T002", "Approver"),
    ]:
        session.add(
            Employee(
                employee_id=employee_id,
                first_name=first_name,
                last_name="User",
                full_name=f"{first_name} User",
                work_email=f"{employee_id.lower()}@example.com",
                hire_date=date(2025, 1, 1),
                employment_status="Active",
                employment_type="Full-time",
                department_id="D01",
                role_id="R01",
            )
        )

    session.add(
        LeaveType(
            leave_type_code="CL",
            leave_type_name="Casual Leave",
            pay_type="Paid",
            annual_quota_days=12,
            prorated_for_joiners="Y",
            carry_forward_allowed="N",
            max_carry_forward_days=0,
            policy_note="Test leave type",
        )
    )
    session.add(
        LeaveType(
            leave_type_code="SL",
            leave_type_name="Sick Leave",
            pay_type="Paid",
            annual_quota_days=12,
            prorated_for_joiners="Y",
            carry_forward_allowed="N",
            max_carry_forward_days=0,
            policy_note="Test sick leave",
        )
    )
    session.add(
        LeaveBalance(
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
        )
    )
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_working_days_excludes_weekends(db):
    assert working_days(
        db, date(2025, 4, 7), date(2025, 4, 11)
    ) == 5


def test_working_days_rejects_reversed_dates(db):
    with pytest.raises(HTTPException) as exc:
        working_days(db, date(2025, 4, 10), date(2025, 4, 7))

    assert exc.value.status_code == 400


def test_working_days_excludes_configured_holiday(db):
    db.add(
        Holiday(
            holiday_date=date(2025, 4, 7),
            holiday_name="Test holiday",
            holiday_type="Public",
            weekday="Monday",
            falls_on_weekend="N",
            calendar_note="Test",
        )
    )
    db.commit()

    assert working_days(
        db, date(2025, 4, 7), date(2025, 4, 11)
    ) == 4


def test_apply_leave_rejects_unknown_employee(db):
    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-UNKNOWN", "CL",
            date(2027, 4, 5), date(2027, 4, 5),
        )

    assert exc.value.status_code == 404


def test_apply_leave_rejects_reversed_dates(db):
    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-T001", "CL",
            date(2027, 4, 9), date(2027, 4, 5),
        )

    assert exc.value.status_code == 400


def test_apply_leave_rejects_unknown_leave_type(db):
    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-T001", "UNKNOWN",
            date(2027, 4, 5), date(2027, 4, 5),
        )

    assert exc.value.status_code == 400


def test_apply_leave_rejects_dates_without_working_days(db):
    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-T001", "CL",
            date(2027, 4, 10), date(2027, 4, 11),
        )

    assert exc.value.status_code == 400


def test_decide_leave_rejects_unknown_request(db):
    with pytest.raises(HTTPException) as exc:
        decide_leave(
            db, "LR-NOT-FOUND", "EMP-T002", approve=True
        )

    assert exc.value.status_code == 404


def test_leave_type_reference_data_exists(db):
    assert db.get(LeaveType, "CL") is not None


def test_leave_balance_records_have_valid_values(db):
    balance = db.get(
        LeaveBalance, ("EMP-T001", date(2027, 4, 1))
    )

    assert balance is not None
    assert balance.cl_balance >= 0
    assert balance.sl_balance >= 0
    assert balance.el_balance >= 0


def test_apply_leave_creates_pending_request(db):
    request = apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 5),
        reason="Personal work",
    )

    assert request.status == "Pending"
    assert request.days == 1
    assert request.reason == "Personal work"
    assert request.leave_request_id.startswith("LR-")


def test_apply_leave_reserves_pending_balance(db):
    apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 6),
    )

    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-T001", "CL",
            date(2027, 4, 12), date(2027, 4, 16),
        )

    assert exc.value.status_code == 409


def test_approve_leave_deducts_balance(db):
    request = apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 5),
    )

    result = decide_leave(
        db, request.leave_request_id, "EMP-T002", approve=True
    )

    balance = db.get(
        LeaveBalance, ("EMP-T001", date(2027, 4, 1))
    )

    assert result.status == "Approved"
    assert result.approver_id == "EMP-T002"
    assert balance.cl_balance == 4
    assert balance.cl_used == 1


def test_reject_leave_keeps_balance_unchanged(db):
    request = apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 5),
    )

    result = decide_leave(
        db, request.leave_request_id, "EMP-T002", approve=False
    )

    balance = db.get(
        LeaveBalance, ("EMP-T001", date(2027, 4, 1))
    )

    assert result.status == "Rejected"
    assert balance.cl_balance == 5
    assert balance.cl_used == 0


def test_cannot_decide_same_request_twice(db):
    request = apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 5),
    )

    decide_leave(
        db, request.leave_request_id, "EMP-T002", approve=True
    )

    with pytest.raises(HTTPException) as exc:
        decide_leave(
            db, request.leave_request_id, "EMP-T002", approve=False
        )

    assert exc.value.status_code == 409


def test_overlapping_pending_leave_is_rejected(db):
    apply_leave(
        db, "EMP-T001", "CL",
        date(2027, 4, 5), date(2027, 4, 7),
    )

    with pytest.raises(HTTPException) as exc:
        apply_leave(
            db, "EMP-T001", "SL",
            date(2027, 4, 7), date(2027, 4, 8),
        )

    assert exc.value.status_code == 409
