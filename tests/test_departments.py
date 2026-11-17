
from fastapi.testclient import TestClient

from app.main import app
from app.auth import get_current_user
from scripts.seed_example import main as seed

client = TestClient(app)


def test_health():
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_departments_after_seed():
    seed()

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "USR-TEST-ADMIN",
        "role": "ADMIN",
        "employee_id": None,
    }

    try:
        response = client.get("/api/v1/departments")
        assert response.status_code == 200
        assert len(response.json()) == 11

        assert client.get("/api/v1/departments/D99").status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)
