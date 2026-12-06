from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import AUTH_COOKIE_NAME, hash_password
from app.core.config import settings
from app.db.session import Base, SessionLocal, engine
from app.main import app
from app.models.auth import AuthSession, AuthUser


def test_invite_only_login_protects_api_and_logout_revokes_session(monkeypatch):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        user = AuthUser(
            email="engineer@example.test",
            password_hash=hash_password("correct horse battery staple"),
            is_active=True,
        )
        db.add(user)
        db.commit()
        user_id = user.id
        assert user.password_hash != "correct horse battery staple"

    monkeypatch.setattr(settings, "app_env", "local")
    client = TestClient(app)
    assert client.get("/api/v1/projects").status_code == 401
    invalid_login = client.post(
        "/api/v1/auth/login",
        json={"email": "engineer@example.test", "password": "wrong password"},
    )
    assert invalid_login.status_code == 401
    assert invalid_login.json() == {"detail": "Invalid email or password."}

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ENGINEER@example.test", "password": "correct horse battery staple"},
    )
    assert login.status_code == 200
    assert login.json()["user"] == {"id": user_id, "email": "engineer@example.test", "role": "editor"}
    cookie = login.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert client.cookies.get(AUTH_COOKIE_NAME)
    with SessionLocal() as db:
        stored_session = db.scalar(select(AuthSession))
        assert stored_session is not None
        assert stored_session.token_hash != client.cookies.get(AUTH_COOKIE_NAME)

    restored_session = client.get("/api/v1/auth/session")
    assert restored_session.json()["user"]["id"] == user_id
    assert restored_session.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/projects").status_code == 200
    reset = client.post("/api/v1/demo/reset")
    assert reset.status_code == 200
    assert client.get("/api/v1/auth/session").status_code == 200

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert logout.json() == {"status": "signed_out"}
    assert client.get("/api/v1/projects").status_code == 401
    with SessionLocal() as db:
        persisted_user = db.get(AuthUser, user_id)
        persisted_session = db.scalar(select(AuthSession))
        assert persisted_user is not None
        assert persisted_session is not None and persisted_session.revoked_at is not None


def test_read_only_account_can_read_but_cannot_change_demo_data(monkeypatch):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(AuthUser(
            email="viewer@example.test",
            password_hash=hash_password("viewer passphrase is secure"),
            is_active=True,
            role="read_only",
        ))
        db.commit()

    monkeypatch.setattr(settings, "app_env", "local")
    client = TestClient(app)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@example.test", "password": "viewer passphrase is secure"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "read_only"
    assert client.get("/api/v1/projects").status_code == 200
    denied = client.post("/api/v1/demo/seed")
    assert denied.status_code == 403
    assert denied.json() == {"detail": "This account has read-only access."}


def test_public_demo_allows_anonymous_reads_but_denies_writes(monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "app_env", "local")
    monkeypatch.setattr(settings, "public_demo_read_only", True)
    client = TestClient(app)

    session = client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["user"] == {
        "id": "public-demo",
        "email": "Public demo",
        "role": "read_only",
        "is_guest": True,
    }
    assert session.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/projects").status_code == 200
    assert client.post("/api/v1/demo/seed").status_code == 401
