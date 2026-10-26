from calendar import monthrange
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Attendance


def monthly_summary(
    db: Session,
    employee_id: str,
    month: date,
) -> dict:
    """
    Summarize attendance for one employee and calendar month.

    MISSING_CHECKOUT rule:
    Keep the recorded attendance status, but do not infer
    missing work hours. Sum only recorded overtime values.
    """
    start_date = date(month.year, month.month, 1)
    end_date = date(
        month.year,
        month.month,
        monthrange(month.year, month.month)[1],
    )

    records = db.scalars(
        select(Attendance).where(
            Attendance.employee_id == employee_id,
            Attendance.attendance_date >= start_date,
            Attendance.attendance_date <= end_date,
        )
    ).all()

    present_days = 0
    wfh_days = 0
    absent_days = 0
    late_days = 0
    overtime_hours = Decimal("0.00")
    missing_checkouts = 0

    for record in records:
        if record.status == "PRESENT":
            present_days += 1
        elif record.status == "WFH":
            wfh_days += 1
        elif record.status == "ABSENT_LOP":
            absent_days += 1

        if record.late_flag == "Y":
            late_days += 1

        if record.data_quality_flag == "MISSING_CHECKOUT":
            missing_checkouts += 1

        if record.overtime_hours is not None:
            overtime_hours += Decimal(str(record.overtime_hours))

    return {
        "employee_id": employee_id,
        "month": start_date.strftime("%Y-%m"),
        "days_present": present_days,
        "days_wfh": wfh_days,
        "days_absent": absent_days,
        "days_late": late_days,
        "overtime_hours": float(overtime_hours),
        "missing_checkouts": missing_checkouts,
    }