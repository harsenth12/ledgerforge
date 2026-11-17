# LedgerForge

LedgerForge is a FastAPI-based employee management and financial operations platform with payroll, accounting, invoicing, expenses and statutory reporting.

## Project Structure

- `app/` - Main application and API
- `alembic/` - Database migrations
- `tests/` - Automated tests
- `scripts/` - Data loading and utility scripts
- `docs/` - Documentation
- `03_Data/` - Project CSV data
- `phase-1/` - Foundation and employee management
- `phase-2/` - Attendance, payroll and accounting
- `phase-3/` - Advanced business operations
- `phase-4/` - Upcoming deliverables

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

Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, SQLite, Alembic, Pydantic, Pytest, Celery, Redis and Docker.

## Local Setup

1. Clone the repository.
2. Create a virtual environment:

   `python -m venv .venv`

3. Activate the environment.
4. Install dependencies:

   `pip install -r requirements.txt`

5. Create your local `.env` from `.env.example`.
6. Replace `POSTGRES_PASSWORD` and `SECRET_KEY` with your own secure values.
7. Apply migrations:

   `alembic upgrade head`

8. Start the API:

   `uvicorn app.main:app --reload`

API documentation: `http://127.0.0.1:8000/api/v1/docs`

Application endpoints, including health, are under `/api/v1`.

## Docker Deployment

From a new clone, configure secrets and start the complete stack:

```sh
git clone https://github.com/harsenth12/ledgerforge.git
cd ledgerforge
cp .env.example .env
```

On PowerShell, use `Copy-Item .env.example .env` instead of `cp`. Edit `.env`
and set `POSTGRES_PASSWORD` and `SECRET_KEY` to strong, URL-safe values. For
example, generate a value with:

`python -c "import secrets; print(secrets.token_urlsafe(32))"`

Then run:

`docker compose up --build`

Compose starts PostgreSQL, runs migrations and the one-time seed steps, then
starts the API, Redis queue, and Celery worker. Seed progress is recorded in
the database volume, so completed seed steps are not repeated on restart.
The API is available at `http://localhost:8001`; interactive docs are at
`http://localhost:8001/api/v1/docs`, and health is at
`http://localhost:8001/api/v1/health`.
If port 8001 is already in use, set `API_PORT` in `.env` to another host port.

The API requires authentication. Create an initial user interactively after
the stack starts with `docker compose exec api python -m scripts.create_user`.
Do not put credentials in the image or commit `.env`; `.dockerignore` excludes
environment files from the build context.

To queue the default 18-month payroll run, make an authenticated `POST` to
`/api/v1/payroll/bulk` with `{"start_month":"2026-01"}`. Poll
`/api/v1/payroll/bulk/{task_id}` for queue state and progress.

## Data Loading

For a fresh database, apply migrations and load the CSV datasets in this order:

1. `python -m scripts.load_company`
2. `python -m scripts.load_salary --exclude-invalid`
3. `python -m scripts.seed_accounting`
4. `python -m scripts.load_attendance_leave`
5. `python -m scripts.load_expenses`
6. `python -m scripts.load_invoicing`
7. `python -m scripts.load_tax_rules`

The salary loader excludes five known invalid salary structures when `--exclude-invalid` is used. The source CSV data is not modified.

## Tests and Coverage

Run the test suite and measure line coverage:

`python -m pytest --cov=app --cov-report=term-missing --cov-report=xml -q`

Latest verified result (Python 3.14.3):

- 271 tests passed
- 82% code coverage

## Continuous Integration

GitHub Actions workflow: `.github/workflows/ci.yml`

The workflow runs on every push and pull request. It installs dependencies,
applies migrations, loads the project data, runs the test suite, and measures
coverage. This catches regressions in API behavior, business rules, and
database integration before changes are merged.

## Task 17: Free deployment preparation

The browser UI is available at `/`; the API remains under `/api/v1`.
`smoke_test.py` checks health, login, one payroll calculation, and a PDF
payslip. It reads the service URL from `LEDGERFORGE_BASE_URL` and prompts for
the username/password if they are not set as environment variables.

For hosted demos, use only the synthetic records created by
`scripts.seed_demo`. The bundled sample payroll/tax values are explicitly
training data and are not suitable for real payroll decisions. See
[docs/deployment.md](docs/deployment.md) for the free-provider comparison,
Railway/Neon/Upstash setup, smoke-test, and private live-data verification
steps.

## Repository

https://github.com/harsenth12/ledgerforge
