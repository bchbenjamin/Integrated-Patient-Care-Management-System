# Ease Health model artifacts

## Source of truth and local copy

Model weights are not committed to Git and are excluded from the Docker build context. Keep source code and model binaries separate. The current experimental Ease Health GGUF was copied from the training workspace to the Pi with SCP and is stored locally at:

`artifacts/research/ease-health-qwen25-05b-q4_k_m.gguf`

Its adjacent `.metadata.json` and `.sha256` files record provenance, size, quantization, SHA-256 and evaluation status. The verified SHA-256 is:

`037346a14f21ae9f5e4964df1d96b0aa6c272d129be8f7be1a728e0d6f5bedca`

This checkpoint is marked `experimental_not_clinically_approved`. It must not be enabled for patient-facing use or clinical decisions. The Pi copy is a local preservation copy, not a production artifact registry.

## Where a deployment downloads a model from

`app.services.model_artifacts` already supports downloading model files from an S3-compatible object store during container startup. The deployment does not pull weights from the training VM, the Pi, or Git. To make a model available to a deployment, first upload the reviewed artifact to a durable private S3-compatible bucket, then configure these environment variables in the hosting provider's secret/environment settings:

- `S3_ENDPOINT_URL`: object-store endpoint; leave empty for AWS S3.
- `S3_REGION`: bucket region.
- `S3_BUCKET`: private bucket name.
- `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY`: credentials with read-only access to the required object.
- `LLM_OBJECT_KEY`: exact object key, for example `models/research/ease-health-qwen25-05b-q4_k_m.gguf`.
- `LLM_SHA256`: expected SHA-256 of that exact object.
- `LOCAL_LLM_MODEL_PATH`: destination inside the container, normally `/models/ease-health-llm.gguf`.

When local inference is deliberately enabled, set `LOCAL_LLM_ENABLED=true`. Set `LOCAL_LLM_REQUIRED=true` only when the selected model is approved for the intended environment and the service must fail closed if the artifact cannot be downloaded or verified. Production requires `LLM_SHA256`; the downloader verifies the hash before atomically placing the file at the configured path. Never put object-store credentials in Git, Docker build arguments, or public documentation.

For the current experimental checkpoint, the object key above is only a suggested naming convention. No remote bucket/object has been configured or uploaded yet, so there is currently no remote URL from which a fresh deployment can download it. The exact source is the Pi preservation copy until an owner provisions the private artifact bucket and uploads it. Keep `LOCAL_LLM_ENABLED=false` in the Render Free blueprint for now.

## OCR artifacts

The same bootstrap supports a versioned ZIP archive for handwriting OCR using `OCR_OBJECT_KEY` and `OCR_SHA256`, with `HANDWRITING_OCR_MODEL` pointing at the extracted model directory. Only configure this after a complete OCR model archive has passed its held-out evaluation. Do not upload training datasets or unreviewed checkpoints as deployable OCR artifacts.

## Recovery checklist

1. Preserve the source model, metadata and checksum together.
2. Upload the binary to the private object store under a versioned object key.
3. Record the object key, SHA-256, model version, license/provenance and evaluation decision in this repository's deployment records.
4. Give the deployment read-only credentials through its secret manager.
5. Enable local inference only in a controlled environment and verify the startup hash check.
6. Keep the model disabled if the artifact is missing, unverified, or not approved for the intended use.
