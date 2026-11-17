
from fastapi import FastAPI, APIRouter, Depends
from fastapi.responses import FileResponse
from pathlib import Path

from .routers import financial_reports
from .auth import get_current_user

from .routers import (
    departments,
    employees,
    salaries,
    leaves,
    attendance,
    payslips,
    auth,
    invoices,
    expenses,
)

from app.routers import payroll, tax_rules


app = FastAPI(
    title="LedgerForge API",
    version="1.0.0",
    description=(
        "Payroll, accounting and employee data engine "
        "for Zenith Nova Technologies"
    ),
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    openapi_url="/api/v1/openapi.json",
    swagger_ui_oauth2_redirect_url="/api/v1/docs/oauth2-redirect",
)


# All application APIs are versioned under /api/v1
api_v1 = APIRouter(prefix="/api/v1")


@api_v1.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "service": "ledgerforge",
    }


# Business APIs require authentication
protected = [Depends(get_current_user)]

# Public authentication endpoints
api_v1.include_router(auth.router)

# Protected business endpoints
api_v1.include_router(financial_reports.router, dependencies=protected)
api_v1.include_router(departments.router, dependencies=protected)
api_v1.include_router(employees.router, dependencies=protected)
api_v1.include_router(salaries.router, dependencies=protected)
api_v1.include_router(leaves.router, dependencies=protected)
api_v1.include_router(attendance.router, dependencies=protected)
api_v1.include_router(payslips.router, dependencies=protected)
api_v1.include_router(invoices.router, dependencies=protected)
api_v1.include_router(expenses.router, dependencies=protected)
api_v1.include_router(payroll.router, dependencies=protected)
api_v1.include_router(tax_rules.router, dependencies=protected)

app.include_router(api_v1)


@app.get("/", include_in_schema=False)
def product_ui():
    return FileResponse(
        Path(__file__).resolve().parent.parent / "web" / "index.html",
        media_type="text/html",
    )
