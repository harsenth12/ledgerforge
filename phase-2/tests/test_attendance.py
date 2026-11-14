
from datetime import date

from app.database import SessionLocal
from app.services.attendance_service import monthly_summary


def test_emp_0002_april_2025_summary_matches_hand_count():
    with SessionLocal() as db:
        result = monthly_summary(db, "EMP-0002", date(2025, 4, 1))

    assert result["days_present"] == 2
    assert result["days_wfh"] == 18
    assert result["days_absent"] == 0
    assert result["days_late"] == 1
    assert result["overtime_hours"] == 0.0
    assert result["missing_checkouts"] == 0


def test_summary_only_includes_requested_month():
    with SessionLocal() as db:
        april = monthly_summary(db, "EMP-0002", date(2025, 4, 1))
        may = monthly_summary(db, "EMP-0002", date(2025, 5, 1))

    assert april["month"] == "2025-04"
    assert may["month"] == "2025-05"
    assert april["days_present"] + april["days_wfh"] == 20


def test_three_employees_have_valid_monthly_summaries():
    employee_ids = ["EMP-0002", "EMP-0004", "EMP-0006"]

    with SessionLocal() as db:
        results = [
            monthly_summary(db, employee_id, date(2025, 4, 1))
            for employee_id in employee_ids
        ]

    assert [r["employee_id"] for r in results] == employee_ids

    for result in results:
        assert result["month"] == "2025-04"
        assert result["days_present"] >= 0
        assert result["days_wfh"] >= 0
        assert result["days_absent"] >= 0
        assert result["days_late"] >= 0
        assert result["overtime_hours"] >= 0
        assert result["missing_checkouts"] >= 0


def test_missing_checkout_count_uses_data_quality_flag():
    with SessionLocal() as db:
        result = monthly_summary(db, "EMP-0002", date(2025, 4, 1))

    # Hand-counted CSV has no MISSING_CHECKOUT flags for this month.
    assert result["missing_checkouts"] == 0
