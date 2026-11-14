
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, require_owner_or_hr
from app.services.expense_service import (
    submit_expense,
    approve_expense,
    pay_expense,
    spend_report_by_vendor_and_month,
)

router = APIRouter(prefix="/expenses", tags=["expenses"])


class ExpenseCreate(BaseModel):
    expense_id: str
    expense_date: date
    vendor_id: str
    bill_reference: str
    description: str
    category_account: str
    amount_excl_gst: Decimal = Field(gt=0)
    gst_rate_percent: Decimal = Field(ge=0)
    gst_amount: Decimal = Field(ge=0)
    due_date: date
    department_id: str | None = None


class ExpensePayment(BaseModel):
    payment_date: date
    payment_mode: str


@router.post("/")
def create_expense(
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    try:
        employee_id = current_user.get("employee_id")

        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your user account is not linked to an employee.",
            )

        bill = submit_expense(
            db,
            **payload.model_dump(),
            submitted_by=employee_id,
        )

        db.commit()
        db.refresh(bill)
        return bill

    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/{expense_id}/approve")
def approve_expense_bill(
    expense_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        employee_id = current_user.get("employee_id")

        if not employee_id:
            raise HTTPException(
                status_code=403,
                detail="Your user account is not linked to an employee.",
            )

        bill = approve_expense(
            db,
            expense_id,
            approved_by=employee_id,
            actor_user_id=current_user["user_id"],
        )

        db.commit()
        db.refresh(bill)
        return bill

    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/{expense_id}/pay")
def pay_expense_bill(
    expense_id: str,
    payload: ExpensePayment,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    try:
        bill = pay_expense(
            db,
            expense_id,
            payment_date=payload.payment_date,
            payment_mode=payload.payment_mode,
            paid_by=current_user["user_id"],
        )

        db.commit()
        db.refresh(bill)
        return bill

    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.get("/spend-report")
def get_spend_report(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_owner_or_hr),
):
    return spend_report_by_vendor_and_month(db)
