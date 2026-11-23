
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.accounting_service import (
    trial_balance,
    profit_and_loss,
    balance_sheet,
)
from app.services.export_service import generate_export


router = APIRouter(prefix="/reports", tags=["Financial Reports"])


# -------------------------------------------------------------------
# Existing JSON report endpoints
# -------------------------------------------------------------------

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
        raise HTTPException(
            400,
            "Financial year start cannot be after report date",
        )

    return balance_sheet(db, as_of_date, financial_year_start)


# -------------------------------------------------------------------
# Export column definitions
# -------------------------------------------------------------------

TRIAL_BALANCE_COLUMNS = [
    "account_code",
    "account_name",
    "debit",
    "credit",
]

PROFIT_LOSS_COLUMNS = [
    "row_type",
    "account_code",
    "account_name",
    "account_type",
    "amount",
]

BALANCE_SHEET_COLUMNS = [
    "row_type",
    "account_code",
    "account_name",
    "account_type",
    "balance",
    "total",
]


# -------------------------------------------------------------------
# Shared export response helper
# -------------------------------------------------------------------

def _export_response(
    rows,
    columns,
    file_format,
    filename,
    sheet_name,
):
    normalized_format = file_format.lower()

    if normalized_format not in ("csv", "xlsx"):
        raise HTTPException(
            status_code=400,
            detail="Export format must be csv or xlsx",
        )

    content, media_type = generate_export(
        rows,
        columns,
        normalized_format,
        sheet_name,
    )

    extension = "xlsx" if normalized_format == "xlsx" else "csv"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}.{extension}"'
            )
        },
    )


# -------------------------------------------------------------------
# Trial Balance export
# -------------------------------------------------------------------

@router.get("/trial-balance/export", response_class=Response)
def export_trial_balance(
    start_date: date = Query(...),
    end_date: date = Query(...),
    format: str = Query("csv"),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="Start date must be before end date",
        )

    report = trial_balance(db, start_date, end_date)

    return _export_response(
        report,
        TRIAL_BALANCE_COLUMNS,
        format,
        "trial_balance",
        "Trial Balance",
    )


# -------------------------------------------------------------------
# Profit and Loss export
# -------------------------------------------------------------------

@router.get("/profit-loss/export", response_class=Response)
def export_profit_and_loss(
    start_date: date = Query(...),
    end_date: date = Query(...),
    format: str = Query("csv"),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="Start date must be before end date",
        )

    report = profit_and_loss(db, start_date, end_date)

    rows = [
        {"row_type": "ACCOUNT", **account}
        for account in report["accounts"]
    ]

    for key in ("revenue", "expenses", "profit"):
        rows.append({
            "row_type": "TOTAL",
            "account_code": "",
            "account_name": key.replace("_", " ").title(),
            "account_type": "",
            "amount": report[key],
        })

    return _export_response(
        rows,
        PROFIT_LOSS_COLUMNS,
        format,
        "profit_and_loss",
        "Profit and Loss",
    )


# -------------------------------------------------------------------
# Balance Sheet export
# -------------------------------------------------------------------

@router.get("/balance-sheet/export", response_class=Response)
def export_balance_sheet(
    as_of_date: date = Query(...),
    financial_year_start: date = Query(...),
    format: str = Query("csv"),
    db: Session = Depends(get_db),
):
    if financial_year_start > as_of_date:
        raise HTTPException(
            status_code=400,
            detail="Financial year start cannot be after report date",
        )

    report = balance_sheet(
        db,
        as_of_date,
        financial_year_start,
    )

    rows = [
        {"row_type": "ACCOUNT", **account}
        for account in report["accounts"]
    ]

    for key in (
        "assets",
        "liabilities",
        "equity",
        "current_profit",
        "liabilities_and_equity",
        "difference",
        "balanced",
    ):
        rows.append({
            "row_type": "TOTAL",
            "account_code": "",
            "account_name": key.replace("_", " ").title(),
            "account_type": "",
            "balance": "",
            "total": report[key],
        })

    return _export_response(
        rows,
        BALANCE_SHEET_COLUMNS,
        format,
        "balance_sheet",
        "Balance Sheet",
    )
