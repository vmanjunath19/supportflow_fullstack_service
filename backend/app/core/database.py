import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from app.core.auth import AuthenticatedUser
from app.core.config import get_settings

_pool: AsyncConnectionPool | None = None


async def init_db_pool() -> AsyncConnectionPool | None:
    global _pool
    settings = get_settings()
    if not settings.database_url:
        return None

    if _pool is None:
        _pool = AsyncConnectionPool(
            conninfo=settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
            open=False,
            kwargs={
                "row_factory": dict_row,
                # Required for Supabase Supavisor transaction pooler (port 6543)
                "prepare_threshold": None,
            },
        )
        await _pool.open(wait=True)
    return _pool


async def close_db_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_db_pool() -> AsyncConnectionPool:
    if _pool is None:
        raise RuntimeError(
            "PostgreSQL connection pool is not initialized. "
            "Ensure DATABASE_URL is configured and init_db_pool() ran during startup."
        )
    return _pool


@asynccontextmanager
async def authenticated_connection(
    user: AuthenticatedUser,
) -> AsyncIterator[AsyncConnection]:
    """
    Checks out a pooled PostgreSQL connection and binds the caller's Supabase
    JWT claims to the transaction via `SET LOCAL`, ensuring `auth.uid()`,
    `auth.jwt()`, and PostgreSQL Row-Level Security (RLS) evaluate for this user
    and automatically reset when the connection returns to the pool.
    """
    pool = get_db_pool()
    claims_json = json.dumps(
        {
            "sub": user.id,
            "email": user.email,
            "role": user.role,
            "app_metadata": user.app_metadata,
            "user_metadata": user.user_metadata,
        }
    )

    async with pool.connection() as conn:
        async with conn.transaction():
            await conn.execute("SET LOCAL ROLE authenticated;")
            await conn.execute(
                "SELECT set_config('request.jwt.claims', %s, true), "
                "set_config('request.jwt.claim.sub', %s, true), "
                "set_config('request.jwt.claim.role', %s, true);",
                (claims_json, user.id, user.role),
            )
            yield conn


@asynccontextmanager
async def system_connection() -> AsyncIterator[AsyncConnection]:
    """
    Pooled connection without downgraded user role — reserved strictly for
    background SLA breach and webhook retry workers.
    """
    pool = get_db_pool()
    async with pool.connection() as conn:
        async with conn.transaction():
            yield conn