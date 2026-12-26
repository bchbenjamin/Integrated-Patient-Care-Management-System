import hashlib
from pathlib import Path
import pytest
from app.services.model_artifacts import _verify_file


def test_model_artifact_hash_verification(tmp_path: Path):
    artifact = tmp_path / "model.bin"
    artifact.write_bytes(b"ease-health-model")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    _verify_file(artifact, digest)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        _verify_file(artifact, "0" * 64)
