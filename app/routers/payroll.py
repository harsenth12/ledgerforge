
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import require_owner_or_hr
from app.services.payroll_run_service import (
    create_payroll_run,
    process_payroll_run,
    approve_payroll_run,
    pay_payroll_run,
    reverse_payroll_run,
)

router = APIRouter(prefix="/payroll", tags=["payroll"])


class PayrollRunCreate(BaseModel):
    run_id: str
    period_start: date
    period_end: date


class PayrollApproval(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=100)


class PayrollPayment(BaseModel):
    payment_date: date


class PayrollReversal(BaseModel):
    reversal_date: date


@router.post("/runs")
def create_run(
    payload: PayrollRunCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        run = create_payroll_run(db, **payload.model_dump())
        db.commit()
        db.refresh(run)
        return run
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/runs/{run_id}/process")
def process_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        run = process_payroll_run(db, run_id)
        db.commit()
        db.refresh(run)
        return run
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/runs/{run_id}/approve")
def approve_run(
    run_id: str,
    payload: PayrollApproval,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")
        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to an employee.",
            )

        run = approve_payroll_run(
            db,
            run_id,
            approved_by=employee_id,
            idempotency_key=payload.idempotency_key,
        )
        db.commit()
        db.refresh(run)
        return run
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/runs/{run_id}/pay")
def pay_run(
    run_id: str,
    payload: PayrollPayment,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")
        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to an employee.",
            )

        run = pay_payroll_run(
            db,
            run_id,
            payment_date=payload.payment_date,
            paid_by=current_user["user_id"]
        )
        db.commit()
        db.refresh(run)
        return run
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/runs/{run_id}/reverse")
def reverse_run(
    run_id: str,
    payload: PayrollReversal,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")
        if not employee_id:
            raise HTTPException(
        status_code=403,
        detail="Your account is not linked to an employee.",
    )

        run = reverse_payroll_run(
            db,
            run_id,
            reversal_date=payload.reversal_date,
            reversed_by=current_user["user_id"]
        )
        db.commit()
        db.refresh(run)
        return run
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


from app.services.statutory_report_service import (
    generate_pf_report,
    generate_esi_report,
    generate_tds_report,
)


@router.get("/reports/pf")
def pf_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_pf_report(db, start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/reports/esi")
def esi_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_esi_report(db, start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/reports/tds")
def tds_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        return generate_tds_report(db, start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
