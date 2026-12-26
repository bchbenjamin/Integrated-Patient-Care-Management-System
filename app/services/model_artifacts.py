"""Fetch immutable model artifacts from optional S3-compatible object storage."""

from __future__ import annotations
import hashlib
import os
import tempfile
import zipfile
from pathlib import Path


def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=os.getenv("S3_ENDPOINT_URL") or None,
        region_name=os.getenv("S3_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("S3_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("S3_SECRET_ACCESS_KEY"),
        config=Config(s3={"addressing_style": "path"}),
    )


def _download(client, bucket: str, key: str, destination: Path, expected_sha: str = "") -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".model-", dir=destination.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        client.download_file(bucket, key, str(temp))
        if expected_sha:
            with temp.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if digest.lower() != expected_sha.lower():
                raise ValueError(f"SHA-256 mismatch for model artifact {key}")
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


def _verify_file(path: Path, expected_sha: str) -> None:
    if not expected_sha:
        return
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest.lower() != expected_sha.lower():
        raise ValueError(f"SHA-256 mismatch for model artifact {path.name}")


def bootstrap() -> None:
    app_env = os.getenv("APP_ENV", "development").lower()
    llm_required = os.getenv("LOCAL_LLM_REQUIRED", "false").lower() in {"1", "true", "yes"}
    bucket = os.getenv("S3_BUCKET", "").strip()
    client = _client() if bucket else None

    llm_path = Path(os.getenv("LOCAL_LLM_MODEL_PATH", "/models/ease-health-llm.gguf"))
    llm_key = os.getenv("LLM_OBJECT_KEY", "").strip()
    llm_sha = os.getenv("LLM_SHA256", "").strip()
    if app_env == "production" and llm_required and not llm_sha:
        raise RuntimeError("LLM_SHA256 is required when local inference is mandatory in production.")
    if llm_key and not llm_path.exists():
        if client is None:
            raise RuntimeError("S3_BUCKET is required to fetch the configured LLM artifact.")
        _download(client, bucket, llm_key, llm_path, llm_sha)
    if llm_path.exists() and llm_sha:
        _verify_file(llm_path, llm_sha)
    if app_env == "production" and llm_required and not llm_path.is_file():
        raise RuntimeError("The required local LLM artifact is missing.")

    ocr_setting = os.getenv("HANDWRITING_OCR_MODEL", "").strip()
    ocr_key = os.getenv("OCR_OBJECT_KEY", "").strip()
    ocr_sha = os.getenv("OCR_SHA256", "").strip()
    ocr_path = Path(ocr_setting or "/models/ease-health-trocr-small") if (ocr_setting or ocr_key) else None
    if app_env == "production" and (ocr_setting or ocr_key) and not ocr_sha:
        raise RuntimeError("OCR_SHA256 is required when a handwriting model is configured in production.")
    if ocr_key and ocr_path is not None and not ocr_path.exists():
        if client is None:
            raise RuntimeError("S3_BUCKET is required to fetch the configured OCR artifact.")
        archive_fd, archive_name = tempfile.mkstemp(prefix="ocr-model-", suffix=".zip", dir="/tmp")
        os.close(archive_fd)
        archive = Path(archive_name)
        try:
            _download(client, bucket, ocr_key, archive, ocr_sha)
            ocr_path.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as bundle:
                root = ocr_path.resolve()
                entries = bundle.infolist()
                if len(entries) > 200 or sum(item.file_size for item in entries) > 2_000_000_000:
                    raise ValueError("OCR model archive exceeds extraction limits")
                for item in entries:
                    target = (ocr_path / item.filename).resolve()
                    if root not in target.parents and target != root:
                        raise ValueError("Unsafe path in OCR model archive")
                    bundle.extract(item, ocr_path)
            (ocr_path / ".artifact.sha256").write_text(ocr_sha + "\n", encoding="utf-8")
        finally:
            archive.unlink(missing_ok=True)
    if app_env == "production" and (ocr_setting or ocr_key) and ocr_path is not None:
        marker = ocr_path / ".artifact.sha256"
        if not marker.is_file() or marker.read_text(encoding="utf-8").strip().lower() != ocr_sha.lower():
            raise RuntimeError("The configured OCR model does not have a matching verified artifact marker.")


if __name__ == "__main__":
    bootstrap()
