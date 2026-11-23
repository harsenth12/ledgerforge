
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee, LeaveRequest
from app.services.leave_service import apply_leave, decide_leave
from app.auth import get_current_user

router = APIRouter(tags=["leaves"])

STAFF_ROLES = {"ADMIN", "OWNER", "HR"}


class LeaveApplyIn(BaseModel):
    leave_type_code: str = Field(min_length=2, max_length=10)
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=300)


class LeaveDecisionIn(BaseModel):
    pass


def check_leave_access(employee_id: str, current_user: dict):
    if current_user["role"] == "EMPLOYEE":
        if current_user["employee_id"] != employee_id:
            raise HTTPException(
                status_code=403,
                detail="You can only access your own leave requests",
            )
    elif current_user["role"] not in STAFF_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions",
        )


@router.post("/employees/{employee_id}/leave-requests", status_code=201)
def create_leave_request(
    employee_id: str,
    payload: LeaveApplyIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    check_leave_access(employee_id, current_user)

    return apply_leave(
        db=db,
        employee_id=employee_id,
        leave_type_code=payload.leave_type_code,
        start_date=payload.start_date,
        end_date=payload.end_date,
        reason=payload.reason,
    )


@router.get("/employees/{employee_id}/leave-requests")
def list_leave_requests(
    employee_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    check_leave_access(employee_id, current_user)

    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")

    return db.scalars(
        select(LeaveRequest)
        .where(LeaveRequest.employee_id == employee_id)
        .order_by(LeaveRequest.applied_on.desc())
        .offset(skip)
        .limit(limit)
    ).all()


@router.post("/leave-requests/{request_id}/approve")
def approve_leave(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in STAFF_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only authorised staff can approve leave",
        )

    approver_id = current_user.get("employee_id")
    if not approver_id:
        raise HTTPException(
            status_code=403,
            detail="Approver must be linked to an employee record",
        )

    return decide_leave(db, request_id, approver_id, approve=True)


@router.post("/leave-requests/{request_id}/reject")
def reject_leave(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in STAFF_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only authorised staff can reject leave",
        )

    approver_id = current_user.get("employee_id")
    if not approver_id:
        raise HTTPException(
            status_code=403,
            detail="Approver must be linked to an employee record",
        )

    return decide_leave(db, request_id, approver_id, approve=False)
