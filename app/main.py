from fastapi import FastAPI, Depends
from .routers import financial_reports
from .database import Base, engine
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


Base.metadata.create_all(engine)

app = FastAPI(
    title="LedgerForge API",
    version="0.1.0",
    description="Payroll, accounting and employee data engine for Zenith Nova Technologies",
)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "ledgerforge"}


# Public authentication endpoint


# All business APIs require a valid active-user token
protected = [Depends(get_current_user)]
app.include_router(financial_reports.router, dependencies=protected)
app.include_router(auth.router)

app.include_router(departments.router, dependencies=protected)
app.include_router(employees.router, dependencies=protected)
app.include_router(salaries.router, dependencies=protected)
app.include_router(leaves.router, dependencies=protected)
app.include_router(attendance.router, dependencies=protected)
app.include_router(payslips.router, dependencies=protected)
app.include_router(invoices.router, dependencies=protected)
app.include_router(expenses.router, dependencies=protected)
app.include_router(payroll.router, dependencies=protected)
app.include_router(tax_rules.router, dependencies=protected)

