import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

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
