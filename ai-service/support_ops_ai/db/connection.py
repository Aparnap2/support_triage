"""PostgreSQL database connection and pool management."""

import asyncpg
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional
import structlog

from support_ops_ai.config import settings

logger = structlog.get_logger(__name__)

# Global connection pool
_pool: Optional[asyncpg.Pool] = None


async def get_pool() -> asyncpg.Pool:
    """Get or create the connection pool."""
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            host=settings.database_host,
            port=settings.database_port,
            user=settings.database_user,
            password=settings.database_password,
            database=settings.database_name,
            min_size=2,
            max_size=10,
            command_timeout=60,
        )
        logger.info(
            "database_pool_created",
            host=settings.database_host,
            database=settings.database_name,
        )
    return _pool


async def init_database() -> None:
    """Initialize database by running migrations."""
    pool = await get_pool()

    # Read and execute schema
    schema_path = settings.base_path / "db" / "migrations" / "001_initial_schema.sql"

    # For dev mode, we'll skip actual migration execution
    # In production, use proper migration tool like alembic or flyway
    logger.info("database_initialization_skipped", reason="dev_mode", schema_path=str(schema_path))


async def close_pool() -> None:
    """Close the connection pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("database_pool_closed")


@asynccontextmanager
async def get_db() -> AsyncGenerator[asyncpg.Connection, None]:
    """Get a database connection from the pool."""
    pool = await get_pool()
    async with pool.acquire() as connection:
        yield connection


async def health_check() -> dict:
    """Check database health."""
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "healthy", "pool_size": pool.get_size()}
    except Exception as e:
        logger.error("database_health_check_failed", error=str(e))
        return {"status": "unhealthy", "error": str(e)}
