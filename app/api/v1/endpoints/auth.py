from datetime import timedelta
import secrets
from typing import Optional
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ....core.config import settings
from ....core.database import get_db
from ....core.logging import logger
from ....core.security import create_access_token, decode_access_token, hash_password, verify_password
from ....models.user import User
from ....schemas.auth import (
    AuthResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer_scheme = HTTPBearer(auto_error=False)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _get_allowed_frontend_origins() -> set[str]:
    origins = {origin.rstrip("/") for origin in (settings.CORS_ORIGINS or []) if origin}
    origins.update(
        {
            settings.FRONTEND_URL.rstrip("/"),
            "https://www.asemanyar.ir",
            "https://asemanyar.ir",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
    )
    return origins


def _resolve_frontend_origin(candidate: Optional[str]) -> str:
    if candidate:
        normalized = candidate.strip().rstrip("/")
        if normalized in _get_allowed_frontend_origins():
            return normalized
    return settings.FRONTEND_URL.rstrip("/")


def _oauth_error_redirect(frontend_origin: str, error_code: str) -> RedirectResponse:
    url = f"{frontend_origin}/auth?oauth_error={quote(error_code)}"
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Validate Bearer JWT token and return the authenticated User."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
            headers={"WWW-Authenticate": "Bearer"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    normalized_email = payload.email.strip().lower()

    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip() if payload.full_name else None,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return AuthResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in with email and password",
)
async def login(
    payload: UserLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    normalized_email = payload.email.strip().lower()

    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account uses Google Sign-In. Please continue with Google.",
        )

    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return AuthResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current authenticated user",
)
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post(
    "/logout",
    summary="Sign out current user",
)
async def logout() -> dict[str, str]:
    return {"message": "Logged out successfully"}


@router.get(
    "/google/login",
    summary="Initiate Google OAuth2 authorization flow",
)
async def google_login(
    origin: Optional[str] = Query(default=None, description="Frontend origin URL"),
) -> RedirectResponse:
    frontend_origin = _resolve_frontend_origin(origin)

    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        logger.warning("Google OAuth2 requested but GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET are not configured.")
        return _oauth_error_redirect(frontend_origin, "google_not_configured")

    redirect_uri = (
        settings.GOOGLE_REDIRECT_URI.strip()
        if settings.GOOGLE_REDIRECT_URI and settings.GOOGLE_REDIRECT_URI.strip()
        else f"{frontend_origin}{settings.API_V1_STR}/auth/google/callback"
    )

    state_token = create_access_token(
        subject="google_oauth_state",
        extra_claims={
            "purpose": "google_oauth_state",
            "nonce": secrets.token_urlsafe(16),
            "redirect_uri": redirect_uri,
            "frontend_origin": frontend_origin,
        },
        expires_delta=timedelta(minutes=10),
    )

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state_token,
        "access_type": "online",
        "prompt": "select_account",
    }
    google_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    return RedirectResponse(url=google_url, status_code=status.HTTP_302_FOUND)


@router.get(
    "/google/callback",
    summary="Handle Google OAuth2 callback and issue JWT",
)
async def google_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    default_frontend = _resolve_frontend_origin(None)

    if not state:
        return _oauth_error_redirect(default_frontend, "invalid_state")

    state_payload = decode_access_token(state)
    if not state_payload or state_payload.get("purpose") != "google_oauth_state":
        return _oauth_error_redirect(default_frontend, "invalid_state")

    frontend_origin = _resolve_frontend_origin(state_payload.get("frontend_origin"))
    redirect_uri = state_payload.get("redirect_uri") or (
        settings.GOOGLE_REDIRECT_URI.strip()
        if settings.GOOGLE_REDIRECT_URI and settings.GOOGLE_REDIRECT_URI.strip()
        else f"{frontend_origin}{settings.API_V1_STR}/auth/google/callback"
    )

    if error:
        return _oauth_error_redirect(frontend_origin, error)

    if not code:
        return _oauth_error_redirect(frontend_origin, "missing_code")

    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return _oauth_error_redirect(frontend_origin, "google_not_configured")

    client_kwargs: dict = {"timeout": 15.0}
    if settings.PROXY_URL:
        client_kwargs["proxy"] = settings.PROXY_URL

    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )
            if token_resp.status_code != 200:
                logger.error(f"Google token exchange failed ({token_resp.status_code}): {token_resp.text}")
                return _oauth_error_redirect(frontend_origin, "token_exchange_failed")

            token_data = token_resp.json()
            google_access_token = token_data.get("access_token")
            if not google_access_token:
                return _oauth_error_redirect(frontend_origin, "token_exchange_failed")

            userinfo_resp = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {google_access_token}"},
            )
            if userinfo_resp.status_code != 200:
                logger.error(f"Google userinfo fetch failed ({userinfo_resp.status_code}): {userinfo_resp.text}")
                return _oauth_error_redirect(frontend_origin, "userinfo_failed")

            userinfo = userinfo_resp.json()
    except Exception as exc:
        logger.error(f"Google OAuth2 network error: {exc}")
        return _oauth_error_redirect(frontend_origin, "oauth_network_error")

    email_raw = userinfo.get("email")
    google_sub = userinfo.get("sub")
    if not email_raw or not google_sub:
        return _oauth_error_redirect(frontend_origin, "missing_email")

    if userinfo.get("email_verified") is False:
        return _oauth_error_redirect(frontend_origin, "email_not_verified")

    normalized_email = str(email_raw).strip().lower()
    full_name = (userinfo.get("name") or "").strip()[:120] or None
    avatar_url = (userinfo.get("picture") or "").strip()[:512] or None

    # Find existing user by google_id first, then fallback to email
    result = await db.execute(select(User).where(User.google_id == str(google_sub)))
    user = result.scalar_one_or_none()

    if user is None:
        result = await db.execute(select(User).where(User.email == normalized_email))
        user = result.scalar_one_or_none()

    if user is not None:
        if not user.is_active:
            return _oauth_error_redirect(frontend_origin, "account_deactivated")

        changed = False
        if not user.google_id:
            user.google_id = str(google_sub)
            changed = True
        if avatar_url and user.avatar_url != avatar_url:
            user.avatar_url = avatar_url
            changed = True
        if full_name and not user.full_name:
            user.full_name = full_name
            changed = True
        if changed:
            await db.commit()
            await db.refresh(user)
    else:
        user = User(
            email=normalized_email,
            hashed_password=None,
            full_name=full_name,
            auth_provider="google",
            google_id=str(google_sub),
            avatar_url=avatar_url,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    app_token = create_access_token(
        subject=user.id,
        extra_claims={"email": user.email, "provider": "google"},
    )
    redirect_target = f"{frontend_origin}/auth#access_token={quote(app_token)}&provider=google"
    return RedirectResponse(url=redirect_target, status_code=status.HTTP_302_FOUND)
