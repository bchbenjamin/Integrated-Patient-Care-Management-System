# Ease Health — Integrated Patient Care Management System

Ease Health is a full-stack patient-care management project built with FastAPI, server-rendered templates, MySQL/TiDB-compatible storage and document-processing tools. It includes patient, doctor and administrator workflows, appointment management, prescriptions, an availability-only pharmacy catalogue, integrations and a constrained assistant UI.

> **Status:** research/portfolio software, not a certified clinical system. Do not use it for unattended clinical decisions or real patient data without separate security, privacy and clinical validation.

## Architecture
- **Web:** FastAPI, Jinja2 templates, static JavaScript/CSS.
- **Database:** MySQL/TiDB via PyMySQL and a lazy, bounded connection pool.
- **Authentication:** signed Starlette sessions and bcrypt. Production requires a strong `SESSION_SECRET`.
- **AI:** local-only OpenAI-compatible endpoint via `langchain-openai`; llama.cpp runs in the same Docker container. No external LLM API is required.
- **OCR:** Tesseract for printed/scanned text, PyMuPDF for PDFs, and an experimental TrOCR word-candidate path for handwriting. Every candidate is unverified.
- **PDF:** WeasyPrint with Pango/Cairo system dependencies.

The LLM is not a medical knowledge base. Fine-tuning teaches workflow behaviour; current patient facts must come from authenticated database retrieval at request time. Never train on patient records. The local patient assistant is limited to administrative workflows; it must not provide diagnosis or medication advice.

## Local development
Python 3.11 is supported. Install Tesseract and WeasyPrint native dependencies, then:

```bash
cp .env.example .env
# Configure DB_HOST, DB_USER, DB_PASSWORD, DB_NAME and SESSION_SECRET.
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements-dev.lock
APP_ENV=development .venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

The app expects an existing MySQL/TiDB database. Run `python scripts/migrate.py` for a read-only pending-migration review, then `python scripts/migrate.py --apply` explicitly. Production migrations require `ALLOW_DB_MIGRATIONS=true`; application startup never migrates automatically. `update_db.sql` is a deprecated pointer to `migrations/002_prescriptions.sql`.

## Docker

```bash
cp .env.example .env
# Edit .env; never commit it.
mkdir -p models
# Put the tested GGUF file at models/ease-health-llm.gguf.
docker compose up --build
```

The image uses hashed lockfiles, installs Tesseract and WeasyPrint native libraries, and runs as a non-root user. Compose persists uploads in a named volume and bind-mounts the local `./models` directory at `/models`; keep model files out of Git. The local model server starts only when LOCAL_LLM_ENABLED=true and the GGUF exists; with the default false setting, no model download or server startup occurs. For production set `LOCAL_LLM_REQUIRED=true` and provide `LLM_SHA256`; startup fails closed if the artifact is missing or its hash does not match.

Production must set `SESSION_SECRET`, `SESSION_HTTPS_ONLY=true`, database TLS credentials and persistent upload/object storage. Never commit `.env` or model weights.

## Health checks
- `GET /healthz` — process health, independent of database.
- `GET /readyz` — database readiness, plus local LLM health when `LOCAL_LLM_REQUIRED=true`; HTTP 503 when a required dependency is unavailable.

## Tests and lint

```bash
APP_ENV=development SESSION_SECRET=test-only-secret PYTHONPATH=. .venv/bin/pytest -q
.venv/bin/ruff check app scripts tests
```

OCR tests require the Tesseract executable, not just its Python wrapper.

## Local model training

LLM/OCR training packages are excluded from the production image. The image installs a CPU-only PyTorch/Transformers runtime for the optional handwriting model:

```bash
uv pip install --python .venv/bin/python -r requirements-training.txt
.venv/bin/python scripts/generate_synthetic_ai_dataset.py
.venv/bin/python scripts/train_small_llm.py
```

Qwen2.5-0.5B-Instruct was LoRA fine-tuned on synthetic administrative examples; evaluation exposed unsafe medication answers, so that checkpoint is not approved. Qwen2.5-1.5B-Instruct Q4_K_M was benchmarked but hallucinated a medicine from ambiguous OCR and failed the structured tool-call test; it is not approved. TrOCR-small is fine-tuned on Kaggle Doctor's Handwritten Prescription BD word crops with held-out evaluation; its output is limited to unverified medicine-name candidates. See `docs/MODEL_TRAINING.md`. Keep datasets/checkpoints/weights out of Git.

## OCR safety
Uploads are size-limited and validated by signature and dimensions; PDFs are page-limited. OCR may misread names, strengths, decimals and dosage instructions. A clinician/pharmacist must verify every medicine and dose against the original. Never auto-correct or silently fill uncertain fields. See `docs/OCR_EVALUATION.md` for the measured experimental OCR results and current limitations.

See `.env.example` for configuration. `AI_PROVIDER` defaults to `local`; the endpoint defaults to `http://127.0.0.1:8080/v1`. Model path, context length, threads and batch size are configurable.

## S3-compatible model storage

Model weights are deliberately excluded from Git and the Docker build context. When deploying to an S3-compatible object store such as Altare U3, configure `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY`. Set `LLM_OBJECT_KEY` to the GGUF object key and `LLM_SHA256` to its SHA-256; production local inference requires the hash. The container downloads and verifies the model at startup. The handwriting model can be supplied as a ZIP via `OCR_OBJECT_KEY`, `OCR_SHA256` and `HANDWRITING_OCR_MODEL` after evaluation. Keep access keys in the hosting provider's secret settings, never in the repository.

## Known limitations

See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) for disabled workflows, AI/OCR safety limits, external integration status, and deployment boundaries.

## Demo scope

The pharmacy is an availability-only catalogue: it shows in-stock medicines and active patient-specific prescription matches. Prices, cart, ordering and payment are intentionally not part of this project. Admins can create local doctor demo accounts by setting an initial password; the project does not send email.

Patient chat supports read-only access to the signed-in patient’s own appointments and prescriptions, plus appointment drafts. Clinical advice and unvalidated local-model responses are disabled.

The default Docker image does not install PyTorch/TrOCR or llama.cpp. Printed OCR remains available through Tesseract; handwriting recognition and local LLM inference are separate opt-in build/runtime features. See docs/DEPLOYMENT.md before enabling either experimental runtime.
