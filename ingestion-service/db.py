import os
import logging
import asyncpg

logger = logging.getLogger(__name__)
_pool: asyncpg.Pool | None = None

ASYNC_MIN_SIZE = int(os.getenv("PG_POOL_MIN", "1"))
ASYNC_MAX_SIZE = int(os.getenv("PG_POOL_MAX", "5"))

ASYNC_CONN_ARGS = {
    "user": os.getenv("POSTGRES_USER", "postgres"),
    "password": os.getenv("POSTGRES_PASSWORD", "postgres"),
    "database": os.getenv("POSTGRES_DB", "rankflow"),
    "host": os.getenv("POSTGRES_HOST", "postgres"),
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
}


async def init_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            min_size=ASYNC_MIN_SIZE,
            max_size=ASYNC_MAX_SIZE,
            **ASYNC_CONN_ARGS,
        )
        logger.info(
            "Asyncpg pool initialized",
            extra={"host": ASYNC_CONN_ARGS["host"], "min_size": ASYNC_MIN_SIZE, "max_size": ASYNC_MAX_SIZE},
        )
    return _pool


async def get_pool() -> asyncpg.Pool:
    if _pool is None:
        return await init_pool()
    return _pool


async def close_pool():
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
