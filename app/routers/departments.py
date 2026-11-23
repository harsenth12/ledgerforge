"""Department API routes with role-based access control."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Department
from ..schemas import DepartmentOut
from ..auth import require_role


router = APIRouter(
    prefix="/departments",
    tags=["departments"],
)


STAFF_ACCESS = Depends(require_role("ADMIN", "OWNER", "HR"))


@router.get(
    "",
    response_model=list[DepartmentOut],
    dependencies=[STAFF_ACCESS],
)
def list_departments(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return (
        db.query(Department)
        .order_by(Department.department_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/{department_id}",
    response_model=DepartmentOut,
    dependencies=[STAFF_ACCESS],
)
def get_department(
    department_id: str,
    db: Session = Depends(get_db),
):
    department = db.get(Department, department_id)

    if not department:
        raise HTTPException(
            status_code=404,
            detail="Department not found",
        )

    return department