
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee, PayrollRun, PayrollItem
from app.services.payslip_service import generate_payslip_pdf
from app.auth import get_current_user


router = APIRouter(prefix="/payslips", tags=["payslips"])


@router.get("/{employee_id}/{run_id}")
def get_payslip(
    employee_id: str,
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    role = current_user["role"]

    # Employees can access only their own payslips
    if role == "EMPLOYEE":
        if current_user["employee_id"] != employee_id:
            raise HTTPException(
                status_code=403,
                detail="You can only access your own payslips.",
            )

    elif role not in {"ADMIN", "OWNER", "HR"}:
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions.",
        )

    employee = db.get(Employee, employee_id)

    if not employee:
        raise HTTPException(
            status_code=404,
            detail="Employee not found",
        )

    run = db.get(PayrollRun, run_id)

    if not run:
        raise HTTPException(
            status_code=404,
            detail="Payroll run not found",
        )

    item = (
        db.query(PayrollItem)
        .filter_by(
            run_id=run_id,
            employee_id=employee_id,
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Payslip not found",
        )

    data = {
        "company_name": "Zenith Nova Technologies",
        "employee_id": employee.employee_id,
        "employee_name": employee.full_name,
        "period_start": run.period_start.strftime("%d %b %Y"),
        "period_end": run.period_end.strftime("%d %b %Y"),
        "basic": item.basic,
        "hra": item.hra,
        "conveyance": item.conveyance,
        "medical": item.medical,
        "special_allowance": item.special_allowance,
        "overtime_pay": item.overtime_pay,
        "variable_pay": item.variable_pay,
        "gross_pay": item.gross_pay,
        "pf_employee": item.pf_employee,
        "esi_employee": item.esi_employee,
        "professional_tax": item.professional_tax,
        "tds": item.tds,
        "other_deductions": item.other_deductions,
        "total_deductions": item.total_deductions,
        "net_pay": item.net_pay,
    }

    pdf = generate_payslip_pdf(data)

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="payslip_{employee_id}_{run_id}.pdf"'
            )
        },
    )
