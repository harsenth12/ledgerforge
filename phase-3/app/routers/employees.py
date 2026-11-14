
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Employee, Department, Role
from ..schemas import EmployeeCreate, EmployeeUpdate, EmployeeOut
from app.auth import get_current_user


router = APIRouter(prefix="/employees", tags=["employees"])

STAFF_ROLES = {"ADMIN", "OWNER", "HR"}


def require_staff(current_user: dict):
    if current_user["role"] not in STAFF_ROLES:
        raise HTTPException(403, "Insufficient permissions")


def check_employee_access(employee_id: str, current_user: dict):
    if current_user["role"] == "EMPLOYEE":
        if current_user["employee_id"] != employee_id:
            raise HTTPException(
                403,
                "You can only access your own employee data",
            )
    else:
        require_staff(current_user)


@router.get("", response_model=list[EmployeeOut])
def list_employees(
    q: str | None = None,
    department_id: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    query = db.query(Employee)

    if current_user["role"] == "EMPLOYEE":
        query = query.filter(
            Employee.employee_id == current_user["employee_id"]
        )
    else:
        require_staff(current_user)

    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Employee.employee_id.ilike(term),
                Employee.first_name.ilike(term),
                Employee.last_name.ilike(term),
                Employee.full_name.ilike(term),
                Employee.work_email.ilike(term),
            )
        )

    if department_id:
        query = query.filter(Employee.department_id == department_id)

    return (
        query.order_by(Employee.employee_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.post("", response_model=EmployeeOut, status_code=201)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_staff(current_user)

    if db.get(Employee, payload.employee_id):
        raise HTTPException(409, "Employee ID already exists")

    if db.query(Employee).filter(
        Employee.work_email == str(payload.work_email)
    ).first():
        raise HTTPException(409, "Work email already exists")

    if not db.get(Department, payload.department_id):
        raise HTTPException(422, "Department does not exist")

    role = db.get(Role, payload.role_id)

    if not role:
        raise HTTPException(422, "Role does not exist")

    if role.department_id != payload.department_id:
        raise HTTPException(
            422,
            "Role does not belong to the selected department",
        )

    if payload.manager_id and not db.get(Employee, payload.manager_id):
        raise HTTPException(422, "Manager does not exist")

    employee = Employee(**payload.model_dump())
    db.add(employee)

    try:
        db.commit()
        db.refresh(employee)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee conflicts with existing data")

    return employee


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    check_employee_access(employee_id, current_user)

    employee = db.get(Employee, employee_id)

    if not employee:
        raise HTTPException(404, "Employee not found")

    return employee


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: str,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_staff(current_user)

    employee = db.get(Employee, employee_id)

    if not employee:
        raise HTTPException(404, "Employee not found")

    changes = payload.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(422, "Provide at least one field to update")

    for field in (
        "first_name", "last_name", "full_name", "work_email",
        "hire_date", "employment_status", "employment_type",
        "department_id", "role_id",
    ):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null")

    if "work_email" in changes:
        changes["work_email"] = str(changes["work_email"])

        duplicate = db.query(Employee).filter(
            Employee.work_email == changes["work_email"],
            Employee.employee_id != employee_id,
        ).first()

        if duplicate:
            raise HTTPException(409, "Work email already exists")

    department_id = changes.get("department_id", employee.department_id)
    role_id = changes.get("role_id", employee.role_id)

    if "department_id" in changes and not db.get(Department, department_id):
        raise HTTPException(422, "Department does not exist")

    role = db.get(Role, role_id)

    if not role:
        raise HTTPException(422, "Role does not exist")

    if role.department_id != department_id:
        raise HTTPException(
            422,
            "Role does not belong to the selected department",
        )

    if "manager_id" in changes and changes["manager_id"] is not None:
        if changes["manager_id"] == employee_id:
            raise HTTPException(422, "Employee cannot be their own manager")

        if not db.get(Employee, changes["manager_id"]):
            raise HTTPException(422, "Manager does not exist")

    for field, value in changes.items():
        setattr(employee, field, value)

    try:
        db.commit()
        db.refresh(employee)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee conflicts with existing data")

    return employee


@router.delete("/{employee_id}", status_code=200)
def deactivate_employee(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_staff(current_user)

    employee = db.get(Employee, employee_id)

    if not employee:
        raise HTTPException(404, "Employee not found")

    if employee.exit_date is None:
        employee.exit_date = date.today()
        employee.employment_status = "Exited"
        db.commit()

    return {
        "message": "Employee marked as exited; record retained for payroll history",
        "employee_id": employee.employee_id,
        "exit_date": employee.exit_date,
    }


@router.get("/{employee_id}/team", response_model=list[EmployeeOut])
def get_employee_team(
    employee_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    require_staff(current_user)

    manager = db.get(Employee, employee_id)

    if not manager:
        raise HTTPException(404, "Employee not found")

    return (
        db.query(Employee)
        .filter(
            Employee.manager_id == employee_id,
            Employee.exit_date.is_(None),
        )
        .order_by(Employee.employee_id)
        .all()
    )
