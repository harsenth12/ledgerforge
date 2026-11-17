
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from jose import jwt

from app.auth import create_access_token, hash_password
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import User


@pytest.fixture
def auth_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()

    try:
        db.add_all([
            User(
                user_id="USR-ADMIN-TEST",
                username="testadmin",
                password_hash=hash_password("SecureTestPass123!"),
                role="ADMIN",
                is_active=True,
            ),
            User(
                user_id="USR-INACTIVE-TEST",
                username="inactiveuser",
                password_hash=hash_password("SecureTestPass123!"),
                role="EMPLOYEE",
                is_active=False,
            ),
        ])

        db.commit()
    finally:
        db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db

    try:
        print("\nREGISTERED LOGIN ROUTES:")
        for route in app.routes:
            path = getattr(route, "path", None)
            if path == "/api/v1/auth/login":
                print("FOUND:", getattr(route, "methods", None), path)

        with TestClient(app) as client:
            yield client

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_login_success(auth_client):
    response = auth_client.post(
        "/api/v1/auth/login",
        data={
            "username": "testadmin",
            "password": "SecureTestPass123!",
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert "access_token" in result
    assert result["token_type"] == "bearer"


def test_login_wrong_password(auth_client):
    response = auth_client.post(
        "/api/v1/auth/login",
        data={
            "username": "testadmin",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401, response.text


def test_login_unknown_user(auth_client):
    response = auth_client.post(
        "/api/v1/auth/login",
        data={
            "username": "unknownuser",
            "password": "SecureTestPass123!",
        },
    )

    assert response.status_code == 401, response.text


def test_inactive_user_cannot_login(auth_client):
    response = auth_client.post(
        "/api/v1/auth/login",
        data={
            "username": "inactiveuser",
            "password": "SecureTestPass123!",
        },
    )

    assert response.status_code == 401, response.text


def test_expired_jwt_is_rejected(auth_client):
    expired_token = jwt.encode(
        {
            "sub": "USR-ADMIN-TEST",
            "role": "ADMIN",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
        },
        settings.secret_key,
        algorithm="HS256",
    )

    response = auth_client.get(
        "/api/v1/departments",
        headers={
            "Authorization": f"Bearer {expired_token}"
        },
    )

    assert response.status_code == 401, response.text
