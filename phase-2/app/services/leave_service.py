
from datetime import date, timedelta
from decimal import Decimal
import uuid

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Employee,
    Holiday,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
)


# Maps leave type to (available balance field, used balance field).
BALANCE_FIELDS = {
    "CL": ("cl_balance", "cl_used"),
    "SL": ("sl_balance", "sl_used"),
    "EL": ("el_balance", "el_used_fy"),
}

BALANCE_CHECKED_TYPES = frozenset(BALANCE_FIELDS)


def get_latest_balance(db: Session, employee_id: str) -> LeaveBalance:
    """Return the employee's latest leave balance record."""
    balance = db.scalar(
        select(LeaveBalance)
        .where(LeaveBalance.employee_id == employee_id)
        .order_by(LeaveBalance.as_of_date.desc())
        .limit(1)
    )

    if balance is None:
        raise HTTPException(
            status_code=409,
            detail="No leave balance record found for this employee",
        )

    return balance


def working_days(
    db: Session,
    start_date: date,
    end_date: date,
) -> int:
    """Count weekdays, excluding configured holidays."""
    if end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="End date cannot be before start date",
        )

    holidays = set(
        db.scalars(
            select(Holiday.holiday_date).where(
                Holiday.holiday_date >= start_date,
                Holiday.holiday_date <= end_date,
            )
        ).all()
    )

    count = 0
    current = start_date

    while current <= end_date:
        if current.weekday() < 5 and current not in holidays:
            count += 1

        current += timedelta(days=1)

    return count


def get_pending_days(
    db: Session,
    employee_id: str,
    leave_type_code: str,
    exclude_request_id: str | None = None,
) -> Decimal:
    """Return days reserved by pending requests of the same leave type."""
    statement = select(
        func.coalesce(func.sum(LeaveRequest.days), 0)
    ).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.leave_type_code == leave_type_code,
        LeaveRequest.status == "Pending",
    )

    if exclude_request_id is not None:
        statement = statement.where(
            LeaveRequest.leave_request_id != exclude_request_id
        )

    total = db.scalar(statement)
    return Decimal(str(total or 0))


def apply_leave(
    db: Session,
    employee_id: str,
    leave_type_code: str,
    start_date: date,
    end_date: date,
    reason: str | None = None,
) -> LeaveRequest:
    """Validate and create a pending leave request."""
    if end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="End date cannot be before start date",
        )

    employee = db.get(Employee, employee_id)

    if employee is None:
        raise HTTPException(
            status_code=404,
            detail="Employee not found",
        )

    leave_type = db.get(LeaveType, leave_type_code)

    if leave_type is None:
        raise HTTPException(
            status_code=400,
            detail="Unknown leave type",
        )

    days = working_days(db, start_date, end_date)

    if days == 0:
        raise HTTPException(
            status_code=400,
            detail="Selected dates contain no working days",
        )

    # Reject overlapping pending or approved requests.
    overlap = db.scalar(
        select(LeaveRequest.leave_request_id)
        .where(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.status.in_(("Pending", "Approved")),
            LeaveRequest.start_date <= end_date,
            LeaveRequest.end_date >= start_date,
        )
        .limit(1)
    )

    if overlap is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "This date range overlaps an existing pending "
                "or approved leave request"
            ),
        )

    # Validate available balance for CL, SL, and EL.
    # Pending requests reserve balance until they are decided.
    if leave_type_code in BALANCE_CHECKED_TYPES:
        balance = get_latest_balance(db, employee_id)
        balance_field, _ = BALANCE_FIELDS[leave_type_code]

        available = Decimal(
            str(getattr(balance, balance_field) or 0)
        )
        pending_days = get_pending_days(
            db,
            employee_id,
            leave_type_code,
        )

        if available - pending_days < Decimal(days):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Insufficient leave balance after accounting "
                    "for pending requests"
                ),
            )

    request_id = f"LR-{uuid.uuid4().hex[:16].upper()}"

    leave_request = LeaveRequest(
        leave_request_id=request_id,
        employee_id=employee_id,
        leave_type_code=leave_type_code,
        start_date=start_date,
        end_date=end_date,
        days=days,
        reason=reason,
        status="Pending",
        applied_on=date.today(),
        approver_id=None,
        decided_on=None,
    )

    try:
        db.add(leave_request)
        db.commit()
        db.refresh(leave_request)
        return leave_request
    except Exception:
        db.rollback()
        raise


def decide_leave(
    db: Session,
    request_id: str,
    approver_id: str,
    approve: bool,
) -> LeaveRequest:
    """Approve or reject a pending leave request."""
    leave_request = db.get(LeaveRequest, request_id)

    if leave_request is None:
        raise HTTPException(
            status_code=404,
            detail="Leave request not found",
        )

    if leave_request.status != "Pending":
        raise HTTPException(
            status_code=409,
            detail="Only pending requests can be decided",
        )

    approver = db.get(Employee, approver_id)

    if approver is None:
        raise HTTPException(
            status_code=404,
            detail="Approver employee not found",
        )

    try:
        # Deduct balance only when approving CL, SL, or EL.
        if (
            approve
            and leave_request.leave_type_code in BALANCE_CHECKED_TYPES
        ):
            balance = get_latest_balance(
                db,
                leave_request.employee_id,
            )

            balance_field, used_field = BALANCE_FIELDS[
                leave_request.leave_type_code
            ]

            available = Decimal(
                str(getattr(balance, balance_field) or 0)
            )

            # Exclude the current request; check that other pending
            # requests can still be covered after this approval.
            other_pending_days = get_pending_days(
                db,
                leave_request.employee_id,
                leave_request.leave_type_code,
                exclude_request_id=leave_request.leave_request_id,
            )

            required_days = (
                Decimal(leave_request.days) + other_pending_days
            )

            if available < required_days:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Insufficient leave balance to approve this "
                        "request while preserving other pending requests"
                    ),
                )

            new_balance = available - Decimal(leave_request.days)

            # CL and SL balances are integers; EL balance is decimal.
            if leave_request.leave_type_code in ("CL", "SL"):
                new_balance = int(new_balance)

            setattr(balance, balance_field, new_balance)

            current_used = getattr(balance, used_field) or 0
            setattr(
                balance,
                used_field,
                current_used + leave_request.days,
            )

        leave_request.status = "Approved" if approve else "Rejected"
        leave_request.approver_id = approver_id
        leave_request.decided_on = date.today()

        db.commit()
        db.refresh(leave_request)
        return leave_request

    except Exception:
        db.rollback()
        raise
