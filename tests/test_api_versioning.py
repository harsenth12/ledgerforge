from fastapi.testclient import TestClient

from app.main import app


def test_health_route_is_versioned():
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ledgerforge",
    }
    assert client.get("/health").status_code == 404


def test_application_routes_are_versioned():
    application_routes = [
        route.path
        for route in app.routes
        if hasattr(route, "path")
    ]

    assert application_routes
    assert all(
        path.startswith("/api/v1") or path == "/"
        for path in application_routes
    )
    assert app.openapi_url == "/api/v1/openapi.json"
    assert app.docs_url == "/api/v1/docs"


def test_product_ui_is_available():
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Run payroll" in response.text
    assert "Payslip management" in response.text
    assert "My payslips" in response.text
    assert "View PDF" in response.text
