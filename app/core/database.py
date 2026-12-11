import ssl
from typing import AsyncGenerator, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from .config import settings
from .logging import logger


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _build_async_db_url_and_connect_args(raw_url: str) -> tuple[str, dict]:
    """
    Convert a standard PostgreSQL URL (including Neon pooled/unpooled URLs with
    sslmode=require and channel_binding=require) into an asyncpg-compatible URL
    and connect_args dict.
    """
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+asyncpg" not in url.split("://", 1)[0]:
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    parts = urlsplit(url)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)

    ssl_required = False
    filtered_query = []
    for key, value in query_pairs:
        lower_key = key.lower()
        if lower_key == "sslmode":
            if value.lower() in {"require", "verify-ca", "verify-full", "prefer"}:
                ssl_required = True
            continue
        if lower_key == "channel_binding":
            # asyncpg does not accept channel_binding as a URL query parameter
            continue
        filtered_query.append((key, value))

    clean_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_query), parts.fragment)
    )

    connect_args: dict = {}
    if ssl_required or "neon.tech" in (parts.hostname or ""):
        ssl_ctx = ssl.create_default_context()
        connect_args["ssl"] = ssl_ctx

    # Neon pgbouncer / pooled connections require disabling prepared statement cache
    if "-pooler." in (parts.hostname or ""):
        connect_args["statement_cache_size"] = 0

    return clean_url, connect_args


engine: Optional[AsyncEngine] = None
AsyncSessionLocal: Optional[async_sessionmaker[AsyncSession]] = None


def init_engine() -> Optional[AsyncEngine]:
    """Initialize the SQLAlchemy async engine if DATABASE_URL is configured."""
    global engine, AsyncSessionLocal

    if engine is not None:
        return engine

    raw_url = settings.DATABASE_URL
    if not raw_url:
        logger.warning("DATABASE_URL is not configured; database features are disabled.")
        return None

    async_url, connect_args = _build_async_db_url_and_connect_args(raw_url)
    engine = create_async_engine(
        async_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args=connect_args,
    )
    AsyncSessionLocal = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine


async def init_db() -> bool:
    """Create database tables if they do not exist yet."""
    db_engine = init_engine()
    if db_engine is None:
        return False

    # Import models so SQLAlchemy registers them on Base.metadata
    from ..models.user import User  # noqa: F401

    try:
        async with db_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            # Idempotent schema migration for OAuth2 columns on existing users table
            await conn.execute(
                text("ALTER TABLE users ALTER COLUMN hashed_password DROP NOT NULL")
            )
            await conn.execute(
                text(
                    "ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_provider VARCHAR(32) NOT NULL DEFAULT 'local'"
                )
            )
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_id VARCHAR(255)")
            )
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(512)")
            )
            await conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_id ON users (google_id) WHERE google_id IS NOT NULL"
                )
            )
        logger.info("Database connected and tables verified (users).")
        return True
    except Exception as exc:
        logger.error(f"Failed to initialize database: {exc}")
        return False


async def close_db() -> None:
    """Dispose the async database engine on shutdown."""
    global engine, AsyncSessionLocal
    if engine is not None:
        await engine.dispose()
        engine = None
        AsyncSessionLocal = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    if AsyncSessionLocal is None:
        init_engine()
    if AsyncSessionLocal is None:
        raise RuntimeError("Database is not configured (DATABASE_URL missing).")
    async with AsyncSessionLocal() as session:
        yield session
