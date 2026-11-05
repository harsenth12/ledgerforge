
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee
from app.services.attendance_service import monthly_summary
from app.auth import get_current_user

router = APIRouter(tags=["attendance"])

STAFF_ROLES = {"ADMIN", "OWNER", "HR"}


@router.get("/employees/{employee_id}/attendance/monthly")
def get_monthly_attendance(
    employee_id: str,
    month: date = Query(
        ...,
        description="Any date within the requested month, e.g. 2025-04-01",
    ),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] == "EMPLOYEE":
        if current_user["employee_id"] != employee_id:
            raise HTTPException(
                status_code=403,
                detail="You can only access your own attendance records",
            )
    elif current_user["role"] not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    employee = db.get(Employee, employee_id)

    if employee is None:
        raise HTTPException(
            status_code=404,
            detail="Employee not found",
        )

    return monthly_summary(
        db=db,
        employee_id=employee_id,
        month=month,
    )
