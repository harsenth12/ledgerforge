# LedgerForge

LedgerForge is a FastAPI-based employee management and financial operations platform.

## Project Structure
- app/ - Main application
- alembic/ - Database migrations
- tests/ - Automated tests
- scripts/ - Utility scripts
- docs/ - Documentation
- 03_Data/ - Project data
- phase-1/ - Foundation and employee management
- phase-2/ - Attendance, payroll and accounting
- phase-3/ - Advanced business operations
- phase-4/ - Upcoming deliverables
- evidence/ - Project evidence

## Completed Phases

### Phase 1
- Company, department and role models
- Employee APIs and hierarchy
- Salary structures and revision history

### Phase 2
- Attendance and leave management
- Payroll and payslips
- Double-entry accounting
- Client invoicing and payments

### Phase 3
- Vendor and expense management
- Payroll-to-ledger integration
- Authentication and role-based security
- Tax and statutory reporting
- Financial reporting APIs

### Phase 4
Reserved for upcoming deliverables.

## Technology Stack
Python, FastAPI, SQLAlchemy, PostgreSQL, SQLite, Alembic, Pydantic, Pytest and Docker.

## Local Setup
1. Clone the repository.
2. Create and activate a Python virtual environment.
3. Install dependencies using `pip install -r requirements.txt`.
4. Configure `.env` using `.env.example`.
5. Run migrations using `alembic upgrade head`.
6. Start the server using `uvicorn app.main:app --reload`.

API documentation: http://127.0.0.1:8000/docs

## Tests
Run `python -m pytest -q`.

Current result: 142 tests passed.

## Repository
https://github.com/harsenth12/ledgerforge
