
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Employee, SalaryRevision, SalaryStructure
from app.auth import get_current_user

router = APIRouter(prefix="/employees", tags=["salaries"])

STAFF_ROLES = {"ADMIN", "OWNER", "HR"}


def check_salary_access(employee_id: str, current_user: dict):
    if current_user["role"] == "EMPLOYEE":
        if current_user["employee_id"] != employee_id:
            raise HTTPException(
                status_code=403,
                detail="You can only access your own salary information",
            )
    elif current_user["role"] not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


@router.get("/{employee_id}/salary")
def get_salary_as_of(
    employee_id: str,
    as_of: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    check_salary_access(employee_id, current_user)

    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")

    structures = (
        db.query(SalaryStructure)
        .filter(
            SalaryStructure.employee_id == employee_id,
            SalaryStructure.effective_from <= as_of,
            (SalaryStructure.effective_to.is_(None))
            | (SalaryStructure.effective_to >= as_of),
        )
        .order_by(
            SalaryStructure.component_id,
            SalaryStructure.effective_from,
        )
        .all()
    )

    seen_components = set()
    for row in structures:
        if row.component_id in seen_components:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Overlapping salary periods detected for component "
                    f"{row.component_id} on {as_of}"
                ),
            )
        seen_components.add(row.component_id)

    return {
        "employee_id": employee_id,
        "as_of": as_of,
        "components": [
            {
                "structure_id": row.structure_id,
                "component_id": row.component_id,
                "component_name": row.component_name,
                "component_type": row.component_type,
                "monthly_amount": row.monthly_amount,
                "effective_from": row.effective_from,
                "effective_to": row.effective_to,
                "revision_id": row.revision_id,
            }
            for row in structures
        ],
        "total_monthly_amount": sum(
            (row.monthly_amount for row in structures),
            start=0,
        ),
    }


@router.get("/{employee_id}/salary/revisions")
def get_salary_revisions(
    employee_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    check_salary_access(employee_id, current_user)

    employee = db.get(Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Employee not found")

    revisions = (
        db.query(SalaryRevision)
        .filter(SalaryRevision.employee_id == employee_id)
        .order_by(
            SalaryRevision.effective_from.desc(),
            SalaryRevision.revision_id.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )

    return revisions
