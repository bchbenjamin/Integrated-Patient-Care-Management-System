import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "docker-entrypoint.sh"


def _run(tmp_path, required, enabled):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "python-called"
    stub = bin_dir / "python"
    model = tmp_path / "mounted-model.gguf"
    model.write_bytes(b"test-only placeholder")
    stub.write_text(
        '#!/bin/sh\nif [ "$1" = "-c" ]; then exit 1; fi\necho called >> "$ENTRYPOINT_MARKER"\nexit 0\n'
    )
    stub.chmod(0o755)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env['PATH']}",
            "LOCAL_LLM_ENABLED": enabled,
            "LOCAL_LLM_REQUIRED": required,
            "LOCAL_LLM_MODEL_PATH": str(model),
            "ENTRYPOINT_MARKER": str(marker),
        }
    )
    result = subprocess.run(["sh", str(SCRIPT), "true"], env=env, text=True, capture_output=True)
    return result, marker


def test_disabled_llm_skips_import_artifact_bootstrap_and_server(tmp_path):
    result, marker = _run(tmp_path, "false", "false")
    assert result.returncode == 0
    assert "disabled" in result.stdout.lower()
    assert not marker.exists()


def test_required_llm_cannot_be_disabled(tmp_path):
    result, marker = _run(tmp_path, "true", "false")
    assert result.returncode != 0
    assert "requires local_llm_enabled=true" in result.stderr.lower()
    assert not marker.exists()


def test_optional_llm_missing_runtime_skips_cleanly(tmp_path):
    result, marker = _run(tmp_path, "false", "true")
    assert result.returncode == 0
    assert "runtime is not installed" in result.stdout.lower()
    assert not marker.exists()


def test_required_llm_missing_runtime_fails_closed(tmp_path):
    result, marker = _run(tmp_path, "true", "true")
    assert result.returncode != 0
    assert "runtime is not installed" in result.stderr.lower()
    assert not marker.exists()
