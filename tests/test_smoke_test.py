import httpx

from smoke_test import run_smoke_test


def test_smoke_test_checks_health_login_payroll_and_payslip():
    requested = []

    def handler(request):
        requested.append(request.url.path)
        if request.url.path == "/api/v1/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"access_token": "test-token"})
        if request.url.path == "/api/v1/employees":
            return httpx.Response(200, json=[{"employee_id": "DEMO-001"}])
        if request.url.path == "/api/v1/payroll/runs/BULK-202504":
            if request.method == "GET" and requested.count(request.url.path) == 1:
                return httpx.Response(
                    404,
                    json={"detail": "Payroll run not found"},
                )
            return httpx.Response(200, json={"status": "PROCESSED"})
        if request.url.path == "/api/v1/payroll/bulk":
            return httpx.Response(202, json={"task_id": "task-1"})
        if request.url.path == "/api/v1/payroll/bulk/task-1":
            return httpx.Response(200, json={"state": "SUCCESS"})
        if request.url.path == "/api/v1/payroll/runs/BULK-202504/approve":
            return httpx.Response(200, json={"status": "APPROVED"})
        if request.url.path == "/api/v1/payslips/DEMO-001/BULK-202504":
            return httpx.Response(
                200,
                content=b"%PDF-demo",
                headers={"content-type": "application/pdf"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(base_url="https://demo.invalid", transport=transport) as client:
        result = run_smoke_test(
            client,
            username="demo",
            password="not-printed",
            poll_interval_seconds=0,
        )

    assert result == [
        "health: PASS",
        "login: PASS",
        "payroll calculation: PASS",
        "payslip: PASS",
    ]
    assert requested == [
        "/api/v1/health",
        "/api/v1/auth/login",
        "/api/v1/employees",
        "/api/v1/payroll/runs/BULK-202504",
        "/api/v1/payroll/bulk",
        "/api/v1/payroll/bulk/task-1",
        "/api/v1/payroll/runs/BULK-202504",
        "/api/v1/payroll/runs/BULK-202504/approve",
        "/api/v1/payslips/DEMO-001/BULK-202504",
    ]


def test_smoke_test_rejects_bad_month_before_network_call():
    transport = httpx.MockTransport(lambda request: httpx.Response(200))
    with httpx.Client(base_url="https://demo.invalid", transport=transport) as client:
        try:
            run_smoke_test(
                client,
                username="demo",
                password="password",
                start_month="2025-13",
            )
        except ValueError as exc:
            assert str(exc) == "start_month must use YYYY-MM format"
        else:
            raise AssertionError("Invalid month should be rejected")


def test_smoke_test_reuses_an_already_approved_run():
    requested = []

    def handler(request):
        requested.append(request.url.path)
        if request.url.path == "/api/v1/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"access_token": "test-token"})
        if request.url.path == "/api/v1/employees":
            return httpx.Response(200, json=[{"employee_id": "DEMO-001"}])
        if request.url.path == "/api/v1/payroll/runs/BULK-202504":
            return httpx.Response(200, json={"status": "APPROVED"})
        if request.url.path == "/api/v1/payslips/DEMO-001/BULK-202504":
            return httpx.Response(
                200,
                content=b"%PDF-demo",
                headers={"content-type": "application/pdf"},
            )
        return httpx.Response(404)

    with httpx.Client(
        base_url="https://demo.invalid",
        transport=httpx.MockTransport(handler),
    ) as client:
        result = run_smoke_test(
            client,
            username="demo",
            password="not-printed",
        )

    assert result[-2:] == ["payroll calculation: PASS", "payslip: PASS"]
    assert "/api/v1/payroll/bulk" not in requested
