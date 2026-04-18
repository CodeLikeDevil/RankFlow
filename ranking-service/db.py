import os
import psycopg2
from psycopg2 import pool
from observability import configure_logging

logger = configure_logging(__name__)

class Database:
    _pool = None

    @classmethod
    def initialize(cls):
        if cls._pool is None:
            try:
                cls._pool = psycopg2.pool.SimpleConnectionPool(
                    int(os.getenv("POSTGRES_POOL_MIN", "1")),
                    int(os.getenv("POSTGRES_POOL_MAX", "20")),
                    user=os.getenv("POSTGRES_USER", "postgres"),
                    password=os.getenv("POSTGRES_PASSWORD", "postgres"),
                    host=os.getenv("POSTGRES_HOST", "postgres"),
                    port=os.getenv("POSTGRES_PORT", "5432"),
                    database=os.getenv("POSTGRES_DB", "rankflow"),
                    connect_timeout=int(os.getenv("POSTGRES_CONNECT_TIMEOUT", "3"))
                )
                logger.info("PostgreSQL connection pool created", extra={
                    "extra_fields": {
                        "event": "db_pool_initialized",
                        "pool_min": int(os.getenv("POSTGRES_POOL_MIN", "1")),
                        "pool_max": int(os.getenv("POSTGRES_POOL_MAX", "20"))
                    }
                })
            except Exception as e:
                logger.error(f"Error connecting to PostgreSQL: {e}", extra={
                    "extra_fields": {
                        "event": "db_pool_failed"
                    }
                })
                raise e

    @classmethod
    def get_connection(cls):
        if cls._pool is None:
            cls.initialize()
        return cls._pool.getconn()

    @classmethod
    def return_connection(cls, conn):
        if cls._pool:
            cls._pool.putconn(conn)

    @classmethod
    def close_all(cls):
        if cls._pool:
            cls._pool.closeall()
            logger.info("PostgreSQL connection pool closed", extra={
                "extra_fields": {
                    "event": "db_pool_closed"
                }
            })
