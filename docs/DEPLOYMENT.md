# Local deployment

## Configure secrets

1. Copy `.env.example` to `../dev.env` (one directory above this repository). Set `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and a random `SESSION_SECRET` (at least 32 bytes).
2. Copy `db.env.example` to `../db.env` (one directory above this repository). Set `MARIADB_DATABASE`, `MARIADB_USER`, and `MARIADB_PASSWORD` to exactly match `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `../dev.env`. Set a separate strong `MARIADB_ROOT_PASSWORD`. Restrict the private file with `chmod 600 ../db.env`.
3. Keep both secret files out of version control. The Compose database service reads only `../db.env`; the application reads only `../dev.env` and never receives the MariaDB root password.

## Start the application

Run `docker compose config -q` to validate configuration, then `docker compose up --build -d`. Compose starts MariaDB first, waits for its health check, then starts the app. MariaDB is bound to `127.0.0.1:3308` for host-side development tools; the application uses the internal `db:3306` network address. The web app binds to `127.0.0.1:8000` by default. Put a reviewed reverse proxy in front before making it externally reachable.

## Initialize or update the schema

Review the migration plan and run migrations explicitly with `ALLOW_DB_MIGRATIONS=true`. Startup does not automatically mutate the database. For a fresh development database only, install development dependencies and run `python scripts/seed.py` once after migrations. Seeding refuses to run when the users table is already populated; do not bypass that guard against an existing database.

Never commit model weights, patient records, `../dev.env`, or `../db.env` secrets. This Compose setup is for local development and validation, not a production deployment recipe.

## Development backups and monitoring

The temporary Oracle development host now has user-level systemd timers:

- ease-health-monitor.timer checks app/DB container health, /healthz, /readyz, and the Ease Health workspace filesystem every five minutes. Failures are recorded in the user journal.
- ease-health-backup.timer runs scripts/backup_db.sh daily. Compressed SQL backups and SHA-256 sidecars are written under /home/ubuntu/ease-health-work/backups with mode 0600; the directory is mode 0700 and local retention is 14 days.
- Run scripts/restore_drill.sh /path/to/backup.sql.gz to restore into a disposable database, compare the restored user count with the live database, and automatically drop the drill database.

A backup and restore drill has been completed successfully. These are local VM backups only, not off-site disaster recovery. Copy backups to a separately secured destination before relying on them for production. The timers run as the ubuntu user and can be inspected with systemctl --user list-timers and journalctl --user -u ease-health-monitor.service.

## Optional model runtimes

The default web image intentionally excludes PyTorch/Transformers (TrOCR) and llama.cpp. Printed OCR continues to use Tesseract. The handwriting model and local LLM are research-only and remain disabled by default.

To build the optional TrOCR runtime, change the ease-health build argument INSTALL_OCR_RUNTIME to "true" in compose.yaml, set OCR_RUNTIME_ENABLED to "true", and set HANDWRITING_OCR_MODEL to a locally mounted, SHA-256-verified model directory. Rebuild the image after changing the build argument. Do not enable it with an unvalidated checkpoint.

To build the optional llama.cpp runtime, change INSTALL_LLM_RUNTIME to "true" in compose.yaml, set LOCAL_LLM_ENABLED to "true", and provide a locally mounted model plus its required SHA-256. Set LOCAL_LLM_REQUIRED to "true" only when a missing or failed model should prevent application startup. If the package is absent and the runtime is optional, the entrypoint skips model download and server startup.

Do not enable the current research checkpoints for patient-facing medical advice, medicine identification, dosage interpretation or autonomous prescription actions. The current router candidate also exceeds the original memory target and has not met the acceptance threshold.

## Pillow advisory tracking

The current package index does not yet provide a Pillow release newer than 13.0.0, so the lockfile scanner still reports CVE-2026-137940. The advisory describes a crash when Pillow ImageMath integer division/modulo is applied to a crafted mode-I TIFF. The application does not call ImageMath, accepts only JPEG/PNG/WebP for image uploads, rejects TIFF, and rejects mode-I images. This is a mitigation for the affected path, not an upstream patch; re-audit and upgrade Pillow as soon as a fixed release is available.
