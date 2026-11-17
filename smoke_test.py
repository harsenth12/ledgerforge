"""Run a non-interactive health, login, payroll, and payslip smoke test."""

import os
import sys
import time
from datetime import date
from getpass import getpass
from urllib.parse import urlparse

import httpx


def run_smoke_test(
    client: httpx.Client,
    *,
    username: str,
    password: str,
    start_month: str = "2025-04",
    employee_id: str | None = None,
    timeout_seconds: int = 900,
    poll_interval_seconds: float = 2,
) -> list[str]:
    if len(start_month) != 7 or start_month[4] != "-":
        raise ValueError("start_month must use YYYY-MM format")
    try:
        month_start = date.fromisoformat(f"{start_month}-01")
    except ValueError as exc:
        raise ValueError("start_month must use YYYY-MM format") from exc

    health = client.get("/api/v1/health")
    health.raise_for_status()
    if health.json().get("status") != "ok":
        raise RuntimeError("Health endpoint returned an unexpected response")

    login = client.post(
        "/api/v1/auth/login",
        data={"username": username, "password": password},
    )
    login.raise_for_status()
    token = login.json().get("access_token")
    if not token:
        raise RuntimeError("Login response did not contain an access token")
    headers = {"Authorization": f"Bearer {token}"}

    if employee_id:
        employee_ids = [employee_id]
    else:
        employees = client.get(
            "/api/v1/employees",
            params={"limit": 100},
            headers=headers,
        )
        employees.raise_for_status()
        employee_ids = [
            item["employee_id"]
            for item in employees.json()
            if item.get("employee_id")
        ]
        if not employee_ids:
            raise RuntimeError("No employees are available for the payslip check")

    run_id = f"BULK-{month_start.year}{month_start.month:02d}"
    existing_run = client.get(
        f"/api/v1/payroll/runs/{run_id}",
        headers=headers,
    )
    existing_status = None
    if existing_run.status_code == 200:
        existing_status = existing_run.json().get("status")
    elif existing_run.status_code != 404:
        existing_run.raise_for_status()

    if existing_status not in {"APPROVED", "PAID"}:
        queued = client.post(
            "/api/v1/payroll/bulk",
            json={"start_month": start_month, "months": 1},
            headers=headers,
        )
        queued.raise_for_status()
        task_id = queued.json().get("task_id")
        if not task_id:
            raise RuntimeError("Payroll response did not contain a task ID")

        deadline = time.monotonic() + timeout_seconds
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Payroll task {task_id} did not finish in time"
                )
            status_response = client.get(
                f"/api/v1/payroll/bulk/{task_id}",
                headers=headers,
            )
            status_response.raise_for_status()
            task_status = status_response.json()
            state = task_status.get("state")

            if state == "SUCCESS":
                break
            if state == "FAILURE":
                raise RuntimeError(
                    "Payroll task failed: "
                    f"{task_status.get('error', 'unknown error')}"
                )
            time.sleep(poll_interval_seconds)

        run_status = client.get(
            f"/api/v1/payroll/runs/{run_id}",
            headers=headers,
        )
        run_status.raise_for_status()
        if run_status.json().get("status") == "PROCESSED":
            approval = client.post(
                f"/api/v1/payroll/runs/{run_id}/approve",
                json={"idempotency_key": f"smoke-test-{run_id}"},
                headers=headers,
            )
            approval.raise_for_status()

    for candidate_id in employee_ids:
        payslip = client.get(
            f"/api/v1/payslips/{candidate_id}/{run_id}",
            headers=headers,
        )
        if payslip.status_code == 404 and employee_id is None:
            continue
        payslip.raise_for_status()
        if not payslip.headers.get("content-type", "").startswith("application/pdf"):
            raise RuntimeError("Payslip endpoint did not return a PDF")
        return [
            "health: PASS",
            "login: PASS",
            "payroll calculation: PASS",
            "payslip: PASS",
        ]

    raise RuntimeError(f"No payslip was available for payroll run {run_id}")


def main() -> int:
    base_url = os.environ.get("LEDGERFORGE_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        print(
            "Set LEDGERFORGE_BASE_URL to the deployed service URL.",
            file=sys.stderr,
        )
        return 2
    parsed_url = urlparse(base_url)
    if not parsed_url.netloc or (
        parsed_url.scheme != "https"
        and parsed_url.hostname not in {"localhost", "127.0.0.1"}
    ):
        print(
            "Use an HTTPS service URL (HTTP is allowed only for localhost).",
            file=sys.stderr,
        )
        return 2

    try:
        username = (
            os.environ.get("LEDGERFORGE_USERNAME")
            or input("Username: ").strip()
        )
        password = (
            os.environ.get("LEDGERFORGE_PASSWORD")
            or getpass("Password: ")
        )
    except EOFError:
        print(
            "Set LEDGERFORGE_USERNAME and LEDGERFORGE_PASSWORD, "
            "or run the smoke test interactively.",
            file=sys.stderr,
        )
        return 2
    employee_id = os.environ.get("SMOKE_EMPLOYEE_ID") or None
    start_month = os.environ.get("SMOKE_PAYROLL_START_MONTH", "2025-04")
    timeout_seconds = int(os.environ.get("SMOKE_TIMEOUT_SECONDS", "900"))

    try:
        with httpx.Client(base_url=base_url, timeout=30) as client:
            results = run_smoke_test(
                client,
                username=username,
                password=password,
                start_month=start_month,
                employee_id=employee_id,
                timeout_seconds=timeout_seconds,
            )
    except (httpx.HTTPError, RuntimeError, TimeoutError, ValueError) as exc:
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        return 1

    print("\n".join(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
