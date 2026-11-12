from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.accounting_service import (
    trial_balance,
    profit_and_loss,
    balance_sheet,
)

router = APIRouter(prefix="/reports", tags=["Financial Reports"])


@router.get("/trial-balance")
def get_trial_balance(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(400, "Start date must be before end date")
    return trial_balance(db, start_date, end_date)


@router.get("/profit-loss")
def get_profit_and_loss(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(400, "Start date must be before end date")
    return profit_and_loss(db, start_date, end_date)


@router.get("/balance-sheet")
def get_balance_sheet(
    as_of_date: date = Query(...),
    financial_year_start: date = Query(...),
    db: Session = Depends(get_db),
):
    if financial_year_start > as_of_date:
        raise HTTPException(400, "Financial year start cannot be after report date")
    return balance_sheet(db, as_of_date, financial_year_start)