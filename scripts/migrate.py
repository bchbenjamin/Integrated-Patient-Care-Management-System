"""Apply ordered SQL migrations explicitly; never run automatically at app startup."""

import argparse
import hashlib
import os
from pathlib import Path

import pymysql
import sqlparse
from dotenv import load_dotenv

load_dotenv()
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def connect():
    ssl_enabled = os.getenv("DB_SSL", "false").lower() in {"1", "true", "yes"}
    ca_path = os.getenv("DB_SSL_CA", "").strip()
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "ipcms"),
        ssl={"ca": ca_path} if ssl_enabled and ca_path else ({} if ssl_enabled else None),
        ssl_verify_cert=ssl_enabled,
        ssl_verify_identity=ssl_enabled,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="Apply pending migrations; default is a dry run."
    )
    args = parser.parse_args()
    if not os.getenv("DB_USER") or not os.getenv("DB_PASSWORD"):
        raise SystemExit("DB_USER and DB_PASSWORD must be explicitly configured.")
    if (
        args.apply
        and os.getenv("APP_ENV", "development").lower() == "production"
        and os.getenv("ALLOW_DB_MIGRATIONS", "false").lower() not in {"1", "true", "yes"}
    ):
        raise SystemExit("Production migrations require ALLOW_DB_MIGRATIONS=true.")

    conn = connect()
    try:
        with conn.cursor() as cursor:
            if args.apply:
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations (filename VARCHAR(255) PRIMARY KEY, checksum CHAR(64) NOT NULL, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
                )
            cursor.execute(
                "SELECT COUNT(*) AS present FROM information_schema.tables WHERE table_schema=%s AND table_name='schema_migrations'",
                (os.getenv("DB_NAME", "ipcms"),),
            )
            if cursor.fetchone()["present"]:
                cursor.execute("SELECT filename, checksum FROM schema_migrations")
                applied = {row["filename"]: row["checksum"] for row in cursor.fetchall()}
            else:
                applied = {}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                content = path.read_text(encoding="utf-8")
                checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
                if path.name in applied:
                    if applied[path.name] != checksum:
                        raise RuntimeError(f"Applied migration was modified: {path.name}")
                    print(f"Already applied: {path.name}")
                    continue
                print(f"Pending: {path.name}")
                if not args.apply:
                    continue
                for statement in sqlparse.split(content):
                    statement = "\n".join(
                        line for line in statement.splitlines() if not line.strip().startswith("--")
                    ).strip()
                    if statement:
                        cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO schema_migrations (filename, checksum) VALUES (%s, %s)",
                    (path.name, checksum),
                )
                print(f"Applied: {path.name}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
