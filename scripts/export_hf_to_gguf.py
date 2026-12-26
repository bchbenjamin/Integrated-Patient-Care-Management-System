#!/usr/bin/env python3
"""Export a merged Hugging Face causal LM to Q4_K_M GGUF for llama.cpp."""

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import llama_cpp
import llama_cpp.llama_cpp as llama


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--keep-f16", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    model = args.model_dir.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not (model / "config.json").is_file():
        parser.error(f"missing config.json in {model}")
    if output.suffix != ".gguf" or args.threads < 1:
        parser.error("output must end in .gguf and threads must be >= 1")
    if output.exists() and not args.force:
        parser.error(f"{output} exists; pass --force to overwrite")
    converter = Path(llama_cpp.__file__).resolve().parent.parent / "bin" / "convert_hf_to_gguf.py"
    if not converter.is_file():
        raise SystemExit(f"converter missing: {converter}")
    output.parent.mkdir(parents=True, exist_ok=True)
    f16 = output.with_name(output.stem + ".f16.gguf")
    if f16.exists() and not args.force:
        parser.error(f"{f16} exists; pass --force to overwrite")
    f16.unlink(missing_ok=True)
    subprocess.run(
        [
            sys.executable,
            str(converter),
            "--outtype",
            "f16",
            "--use-temp-file",
            "--outfile",
            str(f16),
            str(model),
        ],
        check=True,
    )
    params = llama.llama_model_quantize_default_params()
    params.ftype = llama.LLAMA_FTYPE_MOSTLY_Q4_K_M
    params.nthread = args.threads
    result = llama.llama_model_quantize(os.fsencode(f16), os.fsencode(output), ctypes.byref(params))
    if result != 0 or not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise SystemExit(f"llama.cpp quantization failed: {result}")
    digest = file_sha256(output)
    metadata = {
        "source_model": str(model),
        "quantization": "Q4_K_M",
        "size_bytes": output.stat().st_size,
        "sha256": digest,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "experimental_not_clinically_approved",
    }
    output.with_suffix(".gguf.sha256").write_text(f"{digest}  {output.name}\n", encoding="utf-8")
    output.with_suffix(".gguf.metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    if not args.keep_f16:
        f16.unlink(missing_ok=True)
    print(json.dumps(metadata, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
