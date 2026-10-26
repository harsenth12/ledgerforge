
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import delete, func, select

from app.config import settings
from app.database import SessionLocal
from app.models import (
    Attendance,
    Employee,
    Holiday,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)

CHUNK_SIZE = 5000
DATA_DIR = Path(settings.data_dir)


def parse_date(value):
    return date.fromisoformat(value) if value else None


def parse_decimal(value):
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {value}") from exc


def parse_int(value):
    return int(value) if value else None


def read_rows(filename):
    path = DATA_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def require_employee_ids(db, rows, employee_key="employee_id"):
    ids = {row[employee_key] for row in rows if row.get(employee_key)}
    if not ids:
        return
    existing = set(
        db.scalars(
            select(Employee.employee_id).where(Employee.employee_id.in_(ids))
        ).all()
    )
    missing = ids - existing
    if missing:
        sample = ", ".join(sorted(missing)[:10])
        raise ValueError(f"Unknown employee IDs (sample): {sample}")


def load_reference_data(db):
    # Load leave types before attendance, which references them.
    leave_types = list(read_rows("leave_types.csv"))
    db.execute(delete(LeaveType))
    for row in leave_types:
        db.add(
            LeaveType(
                leave_type_code=row["leave_type_code"],
                leave_type_name=row["leave_type_name"],
                pay_type=row["pay_type"],
                annual_quota_days=int(row["annual_quota_days"]),
                prorated_for_joiners=row["prorated_for_joiners"],
                carry_forward_allowed=row["carry_forward_allowed"],
                max_carry_forward_days=int(row["max_carry_forward_days"]),
                policy_note=row["policy_note"] or None,
            )
        )
    db.flush()
    print(f"Loaded leave types: {len(leave_types)}")


def load_attendance(db):
    path = DATA_DIR / "attendance.csv"
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")

    # Replace existing attendance data inside the same transaction.
    db.execute(delete(Attendance))
    total = 0

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        while True:
            chunk = []
            for _ in range(CHUNK_SIZE):
                row = next(reader, None)
                if row is None:
                    break

                chunk.append(
                    {
                        "attendance_id": row["attendance_id"],
                        "employee_id": row["employee_id"],
                        "attendance_date": parse_date(row["attendance_date"]),
                        "weekday": row["weekday"] or None,
                        "status": row["status"],
                        "leave_type_code": row["leave_type_code"] or None,
                        "check_in": row["check_in"] or None,
                        "check_out": row["check_out"] or None,
                        # Do not infer hours when the source value is blank.
                        "hours_worked": parse_decimal(row["hours_worked"]),
                        "overtime_hours": parse_decimal(row["overtime_hours"]),
                        "late_flag": row["late_flag"] or None,
                        "source": row["source"] or None,
                        "data_quality_flag": row["data_quality_flag"] or None,
                        "department_id": row["department_id"] or None,
                    }
                )

            if not chunk:
                break

            db.bulk_insert_mappings(Attendance, chunk)
            total += len(chunk)
            print(f"Attendance rows loaded: {total}")

    print(f"Total attendance rows loaded: {total}")


def load_holidays(db):
    rows = list(read_rows("holidays.csv"))
    db.execute(delete(Holiday))

    for row in rows:
        db.add(
            Holiday(
                holiday_date=parse_date(row["holiday_date"]),
                holiday_name=row["holiday_name"],
                holiday_type=row["holiday_type"],
                weekday=row["weekday"],
                falls_on_weekend=row["falls_on_weekend"],
                calendar_note=row["calendar_note"] or None,
            )
        )

    db.flush()
    print(f"Loaded holidays: {len(rows)}")


def load_leave_requests(db):
    rows = list(read_rows("leave_requests.csv"))
    require_employee_ids(db, rows)

    db.execute(delete(LeaveRequest))
    for row in rows:
        db.add(
            LeaveRequest(
                leave_request_id=row["leave_request_id"],
                employee_id=row["employee_id"],
                leave_type_code=row["leave_type_code"],
                start_date=parse_date(row["start_date"]),
                end_date=parse_date(row["end_date"]),
                days=int(row["days"]),
                reason=row["reason"] or None,
                status=row["status"],
                applied_on=parse_date(row["applied_on"]),
                approver_id=row["approver_id"] or None,
                decided_on=parse_date(row["decided_on"]),
            )
        )

    db.flush()
    print(f"Loaded leave requests: {len(rows)}")


def load_leave_balances(db):
    rows = list(read_rows("leave_balances.csv"))
    require_employee_ids(db, rows)

    db.execute(delete(LeaveBalance))
    for row in rows:
        db.add(
            LeaveBalance(
                employee_id=row["employee_id"],
                as_of_date=parse_date(row["as_of_date"]),
                financial_year=row["financial_year"],
                cl_entitlement=int(row["cl_entitlement"]),
                cl_used=int(row["cl_used"]),
                cl_balance=int(row["cl_balance"]),
                sl_entitlement=int(row["sl_entitlement"]),
                sl_used=int(row["sl_used"]),
                sl_balance=int(row["sl_balance"]),
                el_used_fy=int(row["el_used_fy"]),
                el_balance=Decimal(row["el_balance"]),
                pending_days=int(row["pending_days"]),
            )
        )

    db.flush()
    print(f"Loaded leave balances: {len(rows)}")


def main():
    # All data changes roll back together if any validation/loading fails.
    with SessionLocal() as db:
        with db.begin():
            load_reference_data(db)
            load_holidays(db)
            load_leave_balances(db)
            load_leave_requests(db)
            load_attendance(db)

            print("\nDatabase verification:")
            for label, model in [
                ("Leave types", LeaveType),
                ("Holidays", Holiday),
                ("Leave balances", LeaveBalance),
                ("Leave requests", LeaveRequest),
                ("Attendance", Attendance),
            ]:
                count = db.scalar(select(func.count()).select_from(model))
                print(f"{label}: {count}")


if __name__ == "__main__":
    main()
