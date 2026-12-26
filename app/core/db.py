"""Bounded Neon PostgreSQL or MariaDB pool and short-lived read cache."""

from __future__ import annotations

import copy
import os
import threading
from typing import Any

from cachetools import TTLCache
from dotenv import load_dotenv

load_dotenv()

_pool_lock = threading.Lock()
_cache_lock = threading.RLock()
query_cache: TTLCache = TTLCache(maxsize=512, ttl=30)
_backend = None
_pg_pool = None
_mysql_pool = None


def _get_pool():
    global _backend, _pg_pool, _mysql_pool

    if _backend == "postgres" and _pg_pool is not None:
        return _pg_pool
    if _backend == "mysql" and _mysql_pool is not None:
        return _mysql_pool

    with _pool_lock:
        if os.getenv("DATABASE_URL"):
            if _pg_pool is None:
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool

                _pg_pool = ConnectionPool(
                    conninfo=os.environ["DATABASE_URL"],
                    open=False,
                    min_size=0,
                    max_size=max(1, min(int(os.getenv("DB_POOL_MAX", "4")), 10)),
                    timeout=10,
                    kwargs={
                        "row_factory": dict_row,
                        "connect_timeout": 8,
                        "sslmode": os.getenv("DB_SSLMODE", "require"),
                        "autocommit": True,
                    },
                )
                _pg_pool.open(wait=True, timeout=10)
            _backend = "postgres"
            return _pg_pool

        if _mysql_pool is None:
            import pymysql
            from dbutils.pooled_db import PooledDB

            host = os.getenv("DB_HOST")
            if not host:
                raise RuntimeError("Database is not configured (set DATABASE_URL or DB_HOST).")
            ssl_default = "false" if host.lower() in {"localhost", "127.0.0.1", "::1"} else "true"
            ssl_enabled = os.getenv("DB_SSL", ssl_default).lower() in {"1", "true", "yes"}
            ca = os.getenv("DB_SSL_CA", "/etc/ssl/certs/ca-certificates.crt")
            ssl_options = ({"ca": ca} if os.path.exists(ca) else {}) if ssl_enabled else None
            _mysql_pool = PooledDB(
                creator=pymysql,
                maxconnections=max(1, min(int(os.getenv("DB_POOL_MAX", "8")), 20)),
                mincached=0,
                maxcached=4,
                blocking=True,
                host=host,
                port=int(os.getenv("DB_PORT", "3306")),
                user=os.getenv("DB_USER", ""),
                password=os.getenv("DB_PASSWORD", ""),
                database=os.getenv("DB_NAME", "ipcms"),
                ssl=ssl_options,
                connect_timeout=8,
                read_timeout=20,
                write_timeout=20,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True,
                charset="utf8mb4",
            )
        _backend = "mysql"
        return _mysql_pool


def is_postgres() -> bool:
    return bool(os.getenv("DATABASE_URL")) or _backend == "postgres"


def get_connection():
    pool = _get_pool()
    if is_postgres():
        return pool.getconn(timeout=10)
    return pool.connection()


def release_connection(conn) -> None:
    if _pg_pool is not None and getattr(conn, "_pool", None) is _pg_pool:
        _pg_pool.putconn(conn)
    else:
        conn.close()


def begin_transaction(conn) -> None:
    if is_postgres() and not hasattr(conn, "begin"):
        conn.execute("BEGIN")
    else:
        conn.begin()


def insert_id(cursor):
    connection = getattr(cursor, "connection", None)
    if is_postgres() and _pg_pool is not None and getattr(connection, "_pool", None) is _pg_pool:
        row = cursor.fetchone()
        return row["id"] if row else None
    return cursor.lastrowid


def cache_bust() -> None:
    with _cache_lock:
        query_cache.clear()


def _cache_key(query: str, params: Any):
    if params is None:
        return query
    if isinstance(params, dict):
        return query, tuple(sorted((key, repr(value)) for key, value in params.items()))
    if isinstance(params, (list, tuple)):
        return query, tuple(repr(value) for value in params)
    return query, repr(params)


def execute_query(query: str, params=None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            statement = query
            is_insert = query.lstrip().upper().startswith("INSERT")
            if is_postgres() and is_insert and "RETURNING" not in query.upper():
                statement = query.rstrip().rstrip(";") + " RETURNING id"
            cursor.execute(statement, params)
            result = insert_id(cursor) if is_insert else (None if is_postgres() else cursor.lastrowid)
        command = query.lstrip().upper().split(None, 1)[0]
        if command in {
            "INSERT",
            "UPDATE",
            "DELETE",
            "REPLACE",
            "DROP",
            "CREATE",
            "ALTER",
            "TRUNCATE",
        }:
            cache_bust()
        return result
    finally:
        release_connection(conn)


def _fetch(query: str, params, many: bool):
    upper_query = query.lstrip().upper()
    cacheable = upper_query.startswith("SELECT") and not any(
        marker in upper_query for marker in ("FOR UPDATE", "LOCK IN SHARE MODE")
    )
    key = _cache_key(query, params) if cacheable else None
    if key is not None:
        with _cache_lock:
            if key in query_cache:
                return copy.deepcopy(query_cache[key])

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.fetchall() if many else cursor.fetchone()
        if key is not None:
            with _cache_lock:
                query_cache[key] = copy.deepcopy(result)
        return result
    finally:
        release_connection(conn)


def fetch_one(query: str, params=None):
    return _fetch(query, params, False)


def fetch_all(query: str, params=None):
    return _fetch(query, params, True)
