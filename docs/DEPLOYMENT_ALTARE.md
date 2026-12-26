> Superseded for the current hosting target: use [DEPLOYMENT_RENDER.md](DEPLOYMENT_RENDER.md). This file is retained only as the earlier Altare deployment reference.

# Ease Health demo deployment on Altare

This is an educational/portfolio demonstration, not a clinically validated service. Use synthetic demo accounts and data only. Never upload real patient records.

## Architecture and resources

- One `linux/amd64` Docker App built from this repository's root `Dockerfile`.
- Neon managed PostgreSQL, using the pooled connection string and SSL.
- App listens on `0.0.0.0:$PORT`; use `PORT=8000` if the platform does not inject it.
- Store demo uploads under `UPLOAD_DIR=/data/uploads`, using Altare's persistent `/data` area.
- Keep Voicebox, local llama.cpp inference and experimental TrOCR disabled. Deterministic workflows and printed-document Tesseract OCR remain available.

Start with **1 GiB RAM and 100–125% CPU**. Keep Neon managed and separate. Monitor memory, restarts and latency; increase to 1.5–2 GiB only if measurements justify it. Do not allocate the full 4 GiB team quota to this app.

## Altare environment variables

Set these in Altare's encrypted app settings, never in Git. Use the pooled connection string from the Neon console and retain sslmode=require.

```dotenv
APP_ENV=production
APP_TIMEZONE=Asia/Kolkata
PORT=8000
SESSION_SECRET=<unique-random-secret-at-least-32-bytes>
SESSION_HTTPS_ONLY=true
SESSION_MAX_AGE_SECONDS=1209600
MAX_UPLOAD_BYTES=12582912
UPLOAD_DIR=/data/uploads
DATABASE_URL=<Neon pooled PostgreSQL connection string; sslmode=require>
DB_SSLMODE=require
DB_POOL_MAX=4
ALLOW_DB_SEEDING=false
ALLOW_DB_RESET=false
ALLOW_DB_MIGRATIONS=false
LOCAL_LLM_ENABLED=false
LOCAL_LLM_REQUIRED=false
OCR_RUNTIME_ENABLED=false
VOICE_INPUT_ENABLED=false
```

Do not use local `db.env`, `dev.env` or `voicebox.env`. Do not set `LOCAL_LLM_REQUIRED=true`. Voice dictation depends on the separate local Voicebox service and is disabled in this hosted release. Leave optional Google OAuth/calendar credentials unset unless configuring the hosted callback URL. Email delivery is not included.

## Database initialization

1. Create a new, empty Neon PostgreSQL database/branch and use its pooled connection string. Do not import the development MariaDB database.
2. Run migrations once from the app image/one-off job with the same production DB settings:

   ```bash
   APP_ENV=production ALLOW_DB_MIGRATIONS=true python scripts/migrate.py --apply
   ```

3. Set `ALLOW_DB_MIGRATIONS=false` again and deploy/restart the web app.
   With `DATABASE_URL` set, `scripts/migrate.py` selects `migrations/postgres/`; the original MariaDB migrations remain for local development.
4. Do not run `scripts/seed.py` in production mode. Create synthetic demo accounts through the normal registration flow.

## Build and verification

Select this GitHub repository and deployment branch in Altare, use the repository-root `Dockerfile`, and do not use the development `compose.yaml`. The default image excludes PyTorch/Transformers and llama.cpp.

- Liveness check: `GET /healthz` on port 8000.
- After migrations, verify `GET /readyz` succeeds (database readiness).
- Verify HTTPS, registration/login, role boundaries, appointments, availability-only pharmacy, PDF generation, upload limits and static assets.
- Confirm `/voice/status` reports dictation disabled and research LLM/TrOCR remain disabled.

Keep the previous successful revision for rollback. Back up the Neon database before future schema changes; never reset it as a rollback shortcut.
