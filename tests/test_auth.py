import uuid
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.config import settings
from app.core.database import AsyncSessionLocal, close_db, init_db
from app.main import app
from app.models.user import User


@pytest.mark.asyncio
async def test_auth_register_login_me_flow():
    ok = await init_db()
    assert ok is True, "Neon database should connect and initialize users table"

    test_email = f"test_{uuid.uuid4().hex[:10]}@asemanyar.ir"
    test_password = "StrongPassword123!"

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Register
            reg_resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": test_email,
                    "password": test_password,
                    "full_name": "Test Pilot",
                },
            )
            assert reg_resp.status_code == 201, reg_resp.text
            reg_data = reg_resp.json()
            assert reg_data["token_type"] == "bearer"
            assert reg_data["access_token"]
            assert reg_data["user"]["email"] == test_email
            assert reg_data["user"]["full_name"] == "Test Pilot"

            # 2. Duplicate register should fail with 409
            dup_resp = await client.post(
                "/api/v1/auth/register",
                json={"email": test_email, "password": test_password},
            )
            assert dup_resp.status_code == 409

            # 3. Login with wrong password should fail with 401
            bad_login = await client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": "WrongPassword!"},
            )
            assert bad_login.status_code == 401

            # 4. Login with valid credentials
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": test_password},
            )
            assert login_resp.status_code == 200
            login_data = login_resp.json()
            token = login_data["access_token"]
            assert token
            assert login_data["user"]["email"] == test_email

            # 5. /me without token should fail with 401
            unauth_me = await client.get("/api/v1/auth/me")
            assert unauth_me.status_code == 401

            # 6. /me with Bearer token should succeed
            me_resp = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == test_email

            # 7. Logout endpoint
            logout_resp = await client.post("/api/v1/auth/logout")
            assert logout_resp.status_code == 200
    finally:
        # Clean up test user from database
        if AsyncSessionLocal is not None:
            async with AsyncSessionLocal() as session:
                await session.execute(delete(User).where(User.email == test_email))
                await session.commit()
        await close_db()


@pytest.mark.asyncio
async def test_google_oauth_login_and_callback_flow(monkeypatch):
    ok = await init_db()
    assert ok is True

    test_email = f"google_{uuid.uuid4().hex[:10]}@asemanyar.ir"
    test_google_sub = f"google-sub-{uuid.uuid4().hex[:12]}"

    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", None)

    class MockResponse:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, data=None, headers=None):
            assert "oauth2.googleapis.com/token" in url
            assert data["code"] == "fake-auth-code"
            assert data["redirect_uri"] == "http://localhost:5173/api/v1/auth/google/callback"
            return MockResponse(200, {"access_token": "fake-google-access-token"})

        async def get(self, url, headers=None):
            assert "googleapis.com/oauth2/v3/userinfo" in url
            return MockResponse(
                200,
                {
                    "sub": test_google_sub,
                    "email": test_email,
                    "email_verified": True,
                    "name": "Google Pilot",
                    "picture": "https://example.com/avatar.png",
                },
            )

    monkeypatch.setattr("app.api.v1.endpoints.auth.httpx.AsyncClient", MockAsyncClient)

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Initiate Google login
            login_resp = await client.get(
                "/api/v1/auth/google/login",
                params={"origin": "http://localhost:5173"},
                follow_redirects=False,
            )
            assert login_resp.status_code == 302
            location = login_resp.headers["location"]
            parsed = urlsplit(location)
            assert parsed.netloc == "accounts.google.com"
            qs = parse_qs(parsed.query)
            assert qs["client_id"] == ["test-google-client-id.apps.googleusercontent.com"]
            assert qs["redirect_uri"] == ["http://localhost:5173/api/v1/auth/google/callback"]
            state = qs["state"][0]

            # 2. Callback with invalid state should redirect with error
            bad_cb = await client.get(
                "/api/v1/auth/google/callback",
                params={"code": "fake-auth-code", "state": "invalid-state"},
                follow_redirects=False,
            )
            assert bad_cb.status_code == 302
            assert "oauth_error=invalid_state" in bad_cb.headers["location"]

            # 3. Valid callback creates user and returns JWT in URL fragment
            cb_resp = await client.get(
                "/api/v1/auth/google/callback",
                params={"code": "fake-auth-code", "state": state},
                follow_redirects=False,
            )
            assert cb_resp.status_code == 302
            cb_location = cb_resp.headers["location"]
            assert cb_location.startswith("http://localhost:5173/auth#")
            frag = parse_qs(urlsplit(cb_location).fragment)
            access_token = frag["access_token"][0]
            assert access_token

            # 4. /me with issued JWT returns Google user profile
            me_resp = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            assert me_resp.status_code == 200
            me_data = me_resp.json()
            assert me_data["email"] == test_email
            assert me_data["full_name"] == "Google Pilot"
            assert me_data["auth_provider"] == "google"
            assert me_data["avatar_url"] == "https://example.com/avatar.png"

            # 5. Password login on Google-only account returns clear 401 message
            pw_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": "SomePassword123"},
            )
            assert pw_resp.status_code == 401
            assert "Google" in pw_resp.json()["detail"]
    finally:
        if AsyncSessionLocal is not None:
            async with AsyncSessionLocal() as session:
                await session.execute(delete(User).where(User.email == test_email))
                await session.commit()
        await close_db()
