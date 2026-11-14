
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LeaveRequest
from app.services.leave_service import apply_leave, decide_leave

router = APIRouter(tags=["leaves"])


class LeaveApplyIn(BaseModel):
    leave_type_code: str = Field(min_length=2, max_length=10)
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=300)


class LeaveDecisionIn(BaseModel):
    approver_id: str = Field(min_length=1, max_length=20)


@router.post("/employees/{employee_id}/leave-requests", status_code=201)
def create_leave_request(
    employee_id: str,
    payload: LeaveApplyIn,
    db: Session = Depends(get_db),
):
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
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(LeaveRequest)
        .where(LeaveRequest.employee_id == employee_id)
        .order_by(LeaveRequest.applied_on.desc())
    ).all()


@router.post("/leave-requests/{request_id}/approve")
def approve_leave(
    request_id: str,
    payload: LeaveDecisionIn,
    db: Session = Depends(get_db),
):
    return decide_leave(db, request_id, payload.approver_id, approve=True)


@router.post("/leave-requests/{request_id}/reject")
def reject_leave(
    request_id: str,
    payload: LeaveDecisionIn,
    db: Session = Depends(get_db),
):
    return decide_leave(db, request_id, payload.approver_id, approve=False)
