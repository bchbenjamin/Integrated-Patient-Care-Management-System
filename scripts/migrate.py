"""Apply ordered PostgreSQL or MariaDB SQL migrations explicitly."""

import argparse
import hashlib
import os
from pathlib import Path

import sqlparse
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]
MYSQL_MIGRATIONS = ROOT / "migrations"
PG_MIGRATIONS = MYSQL_MIGRATIONS / "postgres"


def statements(path):
    for raw in sqlparse.split(path.read_text(encoding="utf-8")):
        statement = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("--")).strip()
        if statement:
            yield statement


def run_postgres(apply):
    import psycopg
    from psycopg.rows import dict_row

    conn = psycopg.connect(
        os.environ["DATABASE_URL"],
        connect_timeout=10,
        sslmode=os.getenv("DB_SSLMODE", "require"),
        row_factory=dict_row,
        autocommit=True,
    )
    try:
        if apply:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename VARCHAR(255) PRIMARY KEY,
                    checksum CHAR(64) NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
        present = conn.execute(
            "SELECT to_regclass('public.schema_migrations') IS NOT NULL AS present"
        ).fetchone()["present"]
        applied = {}
        if present:
            rows = conn.execute("SELECT filename, checksum FROM schema_migrations").fetchall()
            applied = {row["filename"]: row["checksum"] for row in rows}

        for path in sorted(PG_MIGRATIONS.glob("*.sql")):
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            if path.name in applied:
                if applied[path.name] != checksum:
                    raise RuntimeError(f"Applied migration was modified: {path.name}")
                print(f"Already applied: {path.name}")
                continue

            print(f"Pending: {path.name}")
            if not apply:
                continue
            with conn.transaction():
                for statement in statements(path):
                    conn.execute(statement)
                conn.execute(
                    """INSERT INTO schema_migrations (filename, checksum)
                       VALUES (%s, %s)""",
                    (path.name, checksum),
                )
            print(f"Applied: {path.name}")
    finally:
        conn.close()


def run_mysql(apply):
    import pymysql

    ca_path = os.getenv("DB_SSL_CA", "").strip()
    ssl_enabled = os.getenv("DB_SSL", "false").lower() in {"1", "true", "yes"}
    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "ipcms"),
        ssl=({"ca": ca_path} if ssl_enabled and ca_path else ({} if ssl_enabled else None)),
        ssl_verify_cert=ssl_enabled,
        ssl_verify_identity=ssl_enabled,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )
    try:
        with conn.cursor() as cursor:
            if apply:
                cursor.execute(
                    """CREATE TABLE IF NOT EXISTS schema_migrations (
                        filename VARCHAR(255) PRIMARY KEY,
                        checksum CHAR(64) NOT NULL,
                        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
            cursor.execute(
                """SELECT COUNT(*) AS present
                   FROM information_schema.tables
                   WHERE table_schema=%s AND table_name='schema_migrations'""",
                (os.getenv("DB_NAME", "ipcms"),),
            )
            applied = {}
            if cursor.fetchone()["present"]:
                cursor.execute("SELECT filename, checksum FROM schema_migrations")
                applied = {row["filename"]: row["checksum"] for row in cursor.fetchall()}

            for path in sorted(MYSQL_MIGRATIONS.glob("*.sql")):
                checksum = hashlib.sha256(path.read_bytes()).hexdigest()
                if path.name in applied:
                    if applied[path.name] != checksum:
                        raise RuntimeError(f"Applied migration was modified: {path.name}")
                    print(f"Already applied: {path.name}")
                    continue
                print(f"Pending: {path.name}")
                if not apply:
                    continue
                for statement in statements(path):
                    cursor.execute(statement)
                cursor.execute(
                    """INSERT INTO schema_migrations (filename, checksum)
                       VALUES (%s, %s)""",
                    (path.name, checksum),
                )
                print(f"Applied: {path.name}")
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply pending migrations; default is dry run.",
    )
    args = parser.parse_args()
    is_production = os.getenv("APP_ENV", "development").lower() == "production"
    migration_allowed = os.getenv("ALLOW_DB_MIGRATIONS", "false").lower() in {"1", "true", "yes"}
    if args.apply and is_production and not migration_allowed:
        raise SystemExit("Production migrations require ALLOW_DB_MIGRATIONS=true.")

    if os.getenv("DATABASE_URL"):
        run_postgres(args.apply)
    else:
        if not os.getenv("DB_USER") or not os.getenv("DB_PASSWORD"):
            raise SystemExit("DB_USER and DB_PASSWORD must be explicitly configured.")
        run_mysql(args.apply)


if __name__ == "__main__":
    main()
