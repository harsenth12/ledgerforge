
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.auth import get_current_user
from app.database import get_db
from app.routers import payroll as payroll_router


@pytest.fixture
def client():
    previous = app.dependency_overrides.copy()
    db = MagicMock()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-ADMIN",
        "role": "ADMIN",
        "employee_id": "EMP-TEST-001",
    }

    try:
        with TestClient(app) as test_client:
            yield test_client, db
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


# --------------------------------------------------
# CREATE PAYROLL RUN
# --------------------------------------------------

def test_create_payroll_run_success(client, monkeypatch):
    test_client, db = client

    monkeypatch.setattr(
        payroll_router,
        "create_payroll_run",
        lambda db, **kwargs: {
            "run_id": kwargs["run_id"],
            "status": "DRAFT",
        },
    )

    response = test_client.post(
        "/api/v1/payroll/runs",
        json={
            "run_id": "API-TEST-001",
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
        },
    )

    assert response.status_code == 200
    assert response.json()["run_id"] == "API-TEST-001"
    db.commit.assert_called_once()
    db.refresh.assert_called_once()


def test_create_payroll_run_validation_error(client, monkeypatch):
    test_client, db = client

    def fail(*args, **kwargs):
        raise ValueError("Invalid payroll period")

    monkeypatch.setattr(
        payroll_router,
        "create_payroll_run",
        fail,
    )

    response = test_client.post(
        "/api/v1/payroll/runs",
        json={
            "run_id": "API-TEST-002",
            "period_start": "2026-02-01",
            "period_end": "2026-01-01",
        },
    )

    assert response.status_code == 400
    db.rollback.assert_called_once()


# --------------------------------------------------
# PROCESS PAYROLL RUN
# --------------------------------------------------

def test_get_payroll_run_success(client):
    test_client, db = client
    db.get.return_value = SimpleNamespace(
        run_id="BULK-202504",
        status="PROCESSED",
        period_start="2025-04-01",
        period_end="2025-04-30",
        employees_paid=1,
        total_gross=50000,
        total_deductions=5000,
        total_net=45000,
        total_employer_cost=56000,
    )

    response = test_client.get("/api/v1/payroll/runs/BULK-202504")

    assert response.status_code == 200
    assert response.json()["run_id"] == "BULK-202504"
    assert response.json()["status"] == "PROCESSED"


def test_get_payroll_run_not_found(client):
    test_client, db = client
    db.get.return_value = None

    response = test_client.get("/api/v1/payroll/runs/UNKNOWN")

    assert response.status_code == 404
    assert response.json()["detail"] == "Payroll run not found"


def test_process_payroll_run_success(client, monkeypatch):
    test_client, db = client

    monkeypatch.setattr(
        payroll_router,
        "process_payroll_run",
        lambda db, run_id: {
            "run_id": run_id,
            "status": "PROCESSED",
        },
    )

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/process"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "PROCESSED"
    db.commit.assert_called_once()


def test_process_payroll_run_validation_error(client, monkeypatch):
    test_client, db = client

    def fail(*args):
        raise ValueError("Run cannot be processed")

    monkeypatch.setattr(
        payroll_router,
        "process_payroll_run",
        fail,
    )

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/process"
    )

    assert response.status_code == 400
    db.rollback.assert_called_once()


# --------------------------------------------------
# APPROVE PAYROLL RUN
# --------------------------------------------------

def test_approve_payroll_run_success(client, monkeypatch):
    test_client, db = client

    monkeypatch.setattr(
        payroll_router,
        "approve_payroll_run",
        lambda db, run_id, **kwargs: {
            "run_id": run_id,
            "status": "APPROVED",
        },
    )

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/approve",
        json={"idempotency_key": "approve-test-key"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    db.commit.assert_called_once()


def test_approve_payroll_run_without_employee_link(client):
    test_client, db = client

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST",
        "role": "ADMIN",
        "employee_id": None,
    }

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/approve",
        json={"idempotency_key": "approve-test-key"},
    )

    assert response.status_code == 403
    db.rollback.assert_called_once()


# --------------------------------------------------
# PAY PAYROLL RUN
# --------------------------------------------------

def test_pay_payroll_run_success(client, monkeypatch):
    test_client, db = client

    monkeypatch.setattr(
        payroll_router,
        "pay_payroll_run",
        lambda db, run_id, **kwargs: {
            "run_id": run_id,
            "status": "PAID",
        },
    )

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/pay",
        json={"payment_date": "2026-02-01"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "PAID"
    db.commit.assert_called_once()


# --------------------------------------------------
# REVERSE PAYROLL RUN
# --------------------------------------------------

def test_reverse_payroll_run_success(client, monkeypatch):
    test_client, db = client

    monkeypatch.setattr(
        payroll_router,
        "reverse_payroll_run",
        lambda db, run_id, **kwargs: {
            "run_id": run_id,
            "status": "REVERSED",
        },
    )

    response = test_client.post(
        "/api/v1/payroll/runs/API-TEST-001/reverse",
        json={"reversal_date": "2026-02-02"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REVERSED"
    db.commit.assert_called_once()


# --------------------------------------------------
# STATUTORY REPORTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "endpoint,service_name",
    [
        ("/reports/pf", "generate_pf_report"),
        ("/reports/esi", "generate_esi_report"),
        ("/reports/tds", "generate_tds_report"),
    ],
)
def test_statutory_report_success(
    client,
    monkeypatch,
    endpoint,
    service_name,
):
    test_client, _ = client

    monkeypatch.setattr(
        payroll_router,
        service_name,
        lambda *args: {
            "report": "test",
            "records": 0,
        },
    )

    response = test_client.get(
        f"/api/v1/payroll{endpoint}",
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
        },
    )

    assert response.status_code == 200
    assert response.json()["report"] == "test"


# --------------------------------------------------
# BULK PAYROLL SUBMISSION
# --------------------------------------------------

def test_bulk_payroll_submission_success(client, monkeypatch):
    test_client, _ = client

    fake_task = SimpleNamespace(id="mock-task-123")

    monkeypatch.setattr(
        payroll_router.celery_app,
        "send_task",
        lambda name, kwargs: fake_task,
    )

    response = test_client.post(
        "/api/v1/payroll/bulk",
        json={"start_month": "2026-01", "months": 18},
    )

    assert response.status_code == 202
    assert response.json()["task_id"] == "mock-task-123"
    assert response.json()["status"] == "QUEUED"

def test_bulk_payroll_queue_failure(client, monkeypatch):
    test_client, _ = client

    def fail(name, kwargs):
        raise RuntimeError("Redis unavailable")

    monkeypatch.setattr(
        payroll_router.celery_app,
        "send_task",
        fail,
    )

    response = test_client.post(
        "/api/v1/payroll/bulk",
        json={"start_month": "2026-01", "months": 18},
    )

    assert response.status_code == 503

# --------------------------------------------------
# BULK PAYROLL VALIDATION
# --------------------------------------------------

@pytest.mark.parametrize(
    "payload",
    [
        {"start_month": "2026-13", "months": 18},
        {"start_month": "January-2026", "months": 18},
        {"start_month": "2026-01", "months": 37},
        {"start_month": "2026-01", "months": 0},
    ],
)
def test_bulk_payroll_rejects_invalid_input(client, payload):
    test_client, _ = client

    response = test_client.post(
        "/api/v1/payroll/bulk",
        json=payload,
    )

    assert response.status_code == 422


# --------------------------------------------------
# BULK PAYROLL PROGRESS
# --------------------------------------------------

@pytest.mark.parametrize(
    "state,expected_key",
    [
        ("PENDING", "message"),
        ("PROGRESS", "progress"),
        ("SUCCESS", "result"),
        ("FAILURE", "error"),
    ],
)
def test_bulk_payroll_status_states(
    client,
    monkeypatch,
    state,
    expected_key,
):
    test_client, _ = client

    task_data = {
        "state": state,
        "info": {
            "current": 2,
            "total": 18,
        },
        "result": {
            "status": "completed",
        },
    }

    monkeypatch.setattr(
        payroll_router.celery_app,
        "AsyncResult",
        lambda task_id: SimpleNamespace(**task_data),
    )

    response = test_client.get(
        "/api/v1/payroll/bulk/mock-task-123"
    )

    assert response.status_code == 200
    assert response.json()["state"] == state
    assert expected_key in response.json()


def test_bulk_payroll_status_backend_failure_returns_503(
    client,
    monkeypatch,
):
    test_client, _ = client

    def fail(_task_id):
        raise RuntimeError("Redis unavailable")

    monkeypatch.setattr(
        payroll_router.celery_app,
        "AsyncResult",
        fail,
    )

    response = test_client.get("/api/v1/payroll/bulk/mock-task-123")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Unable to retrieve payroll task status."
    )


def test_bulk_payroll_progress_returns_exact_metadata(
    client,
    monkeypatch,
):
    test_client, _ = client

    progress = {
        "completed": 5,
        "total": 18,
        "current_month": "2026-05",
        "status": "processing",
    }

    monkeypatch.setattr(
        payroll_router.celery_app,
        "AsyncResult",
        lambda task_id: SimpleNamespace(
            state="PROGRESS",
            info=progress,
            result=None,
        ),
    )

    response = test_client.get(
        "/api/v1/payroll/bulk/mock-task-123"
    )

    assert response.status_code == 200
    assert response.json()["progress"] == progress


def test_bulk_payroll_status_employee_forbidden(client):
    test_client, _ = client

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-EMPLOYEE",
        "role": "EMPLOYEE",
        "employee_id": "EMP-TEST-002",
    }

    response = test_client.get(
        "/api/v1/payroll/bulk/mock-task-123"
    )

    assert response.status_code == 403


def test_bulk_payroll_defaults_to_18_months(client, monkeypatch):
    test_client, _ = client
    captured = {}

    def fake_send_task(name, kwargs):
        captured.update(kwargs)
        return SimpleNamespace(id="default-months-task")

    monkeypatch.setattr(
        payroll_router.celery_app,
        "send_task",
        fake_send_task,
    )

    response = test_client.post(
        "/api/v1/payroll/bulk",
        json={"start_month": "2026-01"},
    )

    assert response.status_code == 202
    assert captured["months"] == 18

# --------------------------------------------------
# AUTHORIZATION
# --------------------------------------------------

def test_employee_cannot_access_payroll_api(client):
    test_client, _ = client

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-EMPLOYEE",
        "role": "EMPLOYEE",
        "employee_id": "EMP-TEST-002",
    }

    response = test_client.post(
        "/api/v1/payroll/bulk",
        json={
            "start_month": "2026-01",
            "months": 18,
        },
    )

    assert response.status_code == 403
