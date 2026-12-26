# Security and safety notes

This is a portfolio/research application, not a validated clinical information system. Use synthetic data only. Do not upload real patient records or expose the application to clinical users.

## Application boundary

- Production requires a unique `SESSION_SECRET` of at least 32 bytes; known placeholders are rejected.
- Production defaults to HTTPS-only session cookies. Use TLS at the edge and set `SESSION_HTTPS_ONLY=true`.
- Responses include `nosniff`, frame-denial, referrer and permissions policy headers; HSTS is enabled in HTTPS production.
- Use a dedicated least-privilege database user and enable verified TLS when supported.
- Keep `.env`, API keys, model files, checkpoints and uploaded documents out of Git.

## Uploads and OCR

- The upload endpoint reads at most `MAX_UPLOAD_BYTES + 1` bytes (12 MB by default) and rejects oversized/empty uploads.
- The OCR service identifies PDFs and raster images from file content rather than trusting the browser's filename or MIME header.
- PDF page limits and image pixel limits reduce decompression/resource abuse.
- OCR text is unverified. Never auto-accept or silently correct a medicine, strength, unit, dose or frequency. Keep the source image available for human comparison.

## AI boundary

- Patient chat is limited to administrative tasks. Diagnosis, symptom interpretation, medication advice and treatment decisions are blocked.
- Appointment drafts require a doctor selected by full name and an explicit future ISO date and 24-hour time. The server returns a confirmation draft; it does not book without confirmation.
- Prescription drafts must use clinician-supplied values. The model must not invent a medicine, dose, frequency, duration or administration time.
- Fine-tuned models are not trusted policy engines. Server-side validation and human confirmation are mandatory.
- Never train on patient records. Fine-tuning does not make a model a current or authoritative medical source.

## Database operations

- `scripts/seed.py` is development-only, requires explicit `ALLOW_DB_SEEDING=true` and a unique `SEED_PASSWORD`, creates tables with `IF NOT EXISTS`, refuses a non-empty users table and never drops tables.
- The legacy database-wide reset utility was removed. Do not add destructive reset commands to deployment automation.
- Back up the database before schema changes. Apply migrations deliberately; production startup never seeds or resets data.

## Deployment checklist

- [ ] HTTPS and secure cookies enabled.
- [ ] Unique session secret configured outside the repository.
- [ ] Database TLS verification enabled and account permissions scoped.
- [ ] Persistent storage configured; uploads are not written to ephemeral container storage.
- [ ] Model artifact hashes verified before loading.
- [ ] `/readyz` passes with required dependencies.
- [ ] No real patient data or secrets in logs, test fixtures, training datasets or model weights.
- [ ] Independent security, privacy, clinical and regulatory review completed before any real-world healthcare use.

## Dependency advisory — Pillow

The current available Pillow release (13.0.0) is still listed for CVE-2026-137940, which concerns `ImageMath` integer division/modulo on crafted signed 32-bit TIFF data. The application does not call `ImageMath`; OCR uploads are restricted to JPEG, PNG and WebP, and 32-bit integer image mode is rejected. Re-run `pip-audit` and upgrade as soon as the upstream patched Pillow release is available. This mitigation reduces the application's exposure but does not make the dependency audit clean.
