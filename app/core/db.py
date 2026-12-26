"""Lazy, bounded MySQL/TiDB connection pool and short-lived read cache."""

from __future__ import annotations
import copy
import os
import threading
from typing import Any
import pymysql
from cachetools import TTLCache
from dbutils.pooled_db import PooledDB
from dotenv import load_dotenv

load_dotenv()
_pool: PooledDB | None = None
_pool_lock = threading.Lock()
_cache_lock = threading.RLock()
query_cache: TTLCache = TTLCache(maxsize=512, ttl=30)


def _get_pool() -> PooledDB:
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is not None:
            return _pool
        host = os.getenv("DB_HOST")
        if not host:
            raise RuntimeError("Database is not configured (DB_HOST is missing).")
        ssl_default = "false" if host.lower() in {"localhost", "127.0.0.1", "::1"} else "true"
        ssl_enabled = os.getenv("DB_SSL", ssl_default).lower() in {"1", "true", "yes"}
        ssl_options = None
        if ssl_enabled:
            ca = os.getenv("DB_SSL_CA", "/etc/ssl/certs/ca-certificates.crt")
            ssl_options = {"ca": ca} if os.path.exists(ca) else {}
        _pool = PooledDB(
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
        return _pool


def get_connection():
    return _get_pool().connection()


def cache_bust() -> None:
    with _cache_lock:
        query_cache.clear()


def _cache_key(query: str, params: Any):
    if params is None:
        return query
    if isinstance(params, dict):
        return query, tuple(sorted((k, repr(v)) for k, v in params.items()))
    if isinstance(params, (list, tuple)):
        return query, tuple(repr(v) for v in params)
    return query, repr(params)


def execute_query(query: str, params=None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.lastrowid
        if query.lstrip().upper().split(None, 1)[0] in {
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
        conn.close()


def _fetch(query: str, params, many: bool):
    upper_query = query.lstrip().upper()
    is_cacheable = upper_query.startswith("SELECT") and not any(
        marker in upper_query for marker in ("FOR UPDATE", "LOCK IN SHARE MODE")
    )
    key = _cache_key(query, params) if is_cacheable else None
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
        conn.close()


def fetch_one(query: str, params=None):
    return _fetch(query, params, False)


def fetch_all(query: str, params=None):
    return _fetch(query, params, True)
