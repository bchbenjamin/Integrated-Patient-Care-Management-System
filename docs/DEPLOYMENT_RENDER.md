# Ease Health demo deployment on Render (free Web Service)

This is an educational/portfolio demonstration, not a clinically validated service. Use synthetic demo accounts and data only. Never upload real patient records.

## Blueprint

The repository-root `render.yaml` defines one **free Render Web Service** using the existing Dockerfile. The Docker runtime is intentional: the image installs the OS libraries used by PDF generation and the Tesseract executable, while leaving optional llama.cpp and TrOCR/PyTorch runtimes disabled. The Dockerfile currently pins Python 3.11.

- Service: `ease-health`
- Runtime: Docker (`./Dockerfile`, repository root context)
- Plan: `free`
- Health check: `GET /healthz` (liveness only; does not require Neon to be reachable during process startup)
- Port: `10000` (Render's default web-service port)
- Database: existing pooled Neon PostgreSQL URL with `sslmode=require`
- Automatic deploys: disabled (`autoDeployTrigger: off`) so a push does not deploy without an explicit manual deploy action.

Render free services spin down after inactivity and can take time to wake on the next request. Their filesystem is ephemeral and no persistent disk is configured. Do not rely on files written to the service filesystem surviving a restart, spin-down, or redeploy. A durable upload feature would need external object storage.

## Create the service

1. Push this repository and `render.yaml` to GitHub `main`.
2. In Render, choose **New + → Blueprint** and connect `bchbenjamin/Integrated-Patient-Care-Management-System`.
3. Select branch `main` and the repository-root `render.yaml`.
4. Review the planned resource: it must show one Web Service on the **Free** plan, with no Render database and no persistent disk.
5. Provide `SESSION_SECRET` and `DATABASE_URL` through Render's secret/environment prompt or the service's Environment page. Never put either value in `render.yaml` or Git. Reuse the existing generated session secret and the existing pooled Neon URL; do not print either in logs or commit them.
6. Confirm the environment values below before deploying. Keep `ALLOW_DB_MIGRATIONS=false`; the Neon PostgreSQL migrations have already been applied. Do not run migrations or reset/seed the database as part of this deployment.
7. Create the Blueprint, then use **Manual Deploy** when ready. Automatic deploys are deliberately disabled.

## Environment configuration

The Blueprint sets the non-secret values. Supply only these two secret values:

- `SESSION_SECRET`: existing generated 96-character random hex secret (384 bits).
- `DATABASE_URL`: existing pooled Neon PostgreSQL connection string, retaining `sslmode=require`.

Other important settings are pinned in the Blueprint: `APP_ENV=production`, `SESSION_HTTPS_ONLY=true`, `DB_SSLMODE=require`, `DB_POOL_MAX=4`, migrations/seeding/reset disabled, and local LLM, TrOCR/OCR runtime and voice input disabled.

Do not import `PORT=8000` from the previous Altare `.env`. Render's service is configured for `PORT=10000`; the Blueprint sets this explicitly. Do not configure `UPLOAD_DIR=/data/uploads` as though `/data` were persistent on the free plan.

## Verification after deployment

- `GET /healthz` should return HTTP 200.
- `GET /readyz` should return HTTP 200 with the database ready. This endpoint checks Neon and is intentionally not the Render liveness probe.
- Verify registration/login, role boundaries, appointments, pharmacy catalogue, PDF generation, upload limits and static assets using synthetic data only.
- Confirm `/voice/status` reports dictation disabled and that local model/TrOCR runtimes remain disabled.

The free instance sleeps when idle. The first request after a sleep may be slow; this is expected. Keep a copy of the deployed commit SHA for rollback. Back up Neon before any future schema migration.
