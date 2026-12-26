"""Auth, profile, tenant members, and company settings."""

from datetime import datetime, timezone

import pytest

from app.models.account import Account
from app.models.account_user import AccountUser
from app.models.account_user_role import AccountUserRole
from app.models.role import Role
from app.models.user import User


def _seed_admin(db):
    now = datetime.now(timezone.utc)
    account = Account(
        name="Acme Corp",
        slug="acme-corp",
        plan="pro",
        status="active",
        settings={},
        created_at=now,
        updated_at=now,
    )
    db.add(account)
    db.flush()
    role = Role(account_id=account.id, name="Admin", slug="admin", description="Full access", created_at=now)
    db.add(role)
    db.flush()
    user = User(email="admin@example.com", name="Admin User", status="active", created_at=now, updated_at=now)
    user.set_password("password123")
    db.add(user)
    db.flush()
    au = AccountUser(account_id=account.id, user_id=user.id, status="active", joined_at=now, created_at=now)
    db.add(au)
    db.flush()
    db.add(AccountUserRole(account_user_id=au.id, role_id=role.id))
    db.commit()
    return user


def _login(client, email="admin@example.com", password="password123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_profile_refresh(client, db):
    _seed_admin(db)
    r = _login(client)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["token_type"] == "bearer"
    assert "password_hash" not in data["user"]
    token = data["access_token"]
    profile = client.get("/api/v1/profile", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    body = profile.json()["data"]
    assert body["email"] == "admin@example.com"
    assert body["account"]["slug"] == "acme-corp"
    assert body["role"]["slug"] == "admin"
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert refreshed.status_code == 200
    assert refreshed.json()["data"]["access_token"]


def test_bad_login_and_auth_required(client, db):
    _seed_admin(db)
    assert _login(client, password="wrong").status_code == 401
    assert client.get("/api/v1/profile").status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "junk"}).status_code == 401
    assert client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "password123"}).status_code == 404


def test_members_and_organization_settings(client, db):
    _seed_admin(db)
    token = _login(client).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    members = client.get("/api/v1/account/members", headers=headers)
    assert members.status_code == 200
    emails = [m["email"] for m in members.json()["data"]]
    assert "admin@example.com" in emails
    org = client.get("/api/v1/account/organization_settings", headers=headers)
    assert org.status_code == 200
    assert org.json()["data"]["name"] == "Acme Corp"
    patched = client.patch(
        "/api/v1/account/organization_settings",
        headers=headers,
        json={"name": "Acme India", "organization": {"timezone": "Asia/Kolkata", "departments": [{"name": "Engineering"}]}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["name"] == "Acme India"
    assert patched.json()["data"]["timezone"] == "Asia/Kolkata"
    assert patched.json()["data"]["departments"][0]["name"] == "Engineering"
    countries = client.get("/api/v1/reference/countries", headers=headers)
    assert countries.status_code == 200
    assert any(c["code"] == "IN" for c in countries.json()["data"]["countries"])


def test_login_validation_does_not_echo_the_password(client, db):
    r = client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "hunter2-secret"})
    assert r.status_code == 422 and "hunter2-secret" not in r.text


def test_production_refuses_placeholder_secrets():
    from pydantic import ValidationError

    from config.settings import Settings

    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="production")
    strong = "k" * 40
    Settings(_env_file=None, APP_ENV="production", SECRET_KEY=strong, JWT_SECRET_KEY=strong, TOKEN_ENCRYPTION_KEY=strong)


def test_login_attempts_are_throttled(client, db, monkeypatch):
    from app.controllers import auth_controller
    from app.helpers.rate_limit import RateLimitResult
    from config.settings import get_settings

    seen = []

    def two_allowed(subject, limit, *, window_seconds=None):
        seen.append(subject)
        allowed = len(seen) <= 2
        return RateLimitResult(allowed=allowed, limit=limit, remaining=0, reset_at=0, retry_after=0 if allowed else 600)

    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(auth_controller, "rate_limit", two_allowed)
    monkeypatch.setattr("app.middleware.rate_limit_middleware.rate_limit", lambda *a, **k: RateLimitResult(True, 1, 1, 0, 0))
    body = {"email": "Nobody@example.com", "password": "wrong-password"}
    codes = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(3)]
    assert codes == [401, 401, 429]
    assert seen[0].startswith("login:nobody@example.com:")
