"""Detect exact-image leakage and conflicting labels in OCR Lance splits."""

import argparse
import hashlib
import json
from pathlib import Path

import lance


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-root", default="/home/ubuntu/ease-health-work/training-data/doctor-prescription-bd/data"
    )
    parser.add_argument("--output", default="artifacts/ocr-data-audit/handwriting-ocr-dedup.json")
    args = parser.parse_args()
    root = Path(args.data_root)
    raw = {
        split: lance.dataset(str(root / f"{split}.lance"))
        .to_table(columns=["id", "image", "medicine_name"])
        .to_pylist()
        for split in ("train", "validation", "test")
    }
    labels = {}
    for split, rows in raw.items():
        for row in rows:
            digest = hashlib.sha256(row["image"]).hexdigest()
            labels.setdefault(digest, set()).add(row["medicine_name"])
    conflicts = {digest for digest, names in labels.items() if len(names) > 1}
    seen = set(conflicts)
    kept = {split: [] for split in raw}
    for split in ("test", "validation", "train"):
        for row in raw[split]:
            digest = hashlib.sha256(row["image"]).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            kept[split].append(row["id"])
    report = {
        "source": "Vishnu1186/handwriting-ocr",
        "deduplication": "SHA-256 exact-image; conflicting-label images excluded; priority test > validation > train",
        "kept_ids": kept,
        "counts": {split: len(ids) for split, ids in kept.items()},
        "removed": {split: len(raw[split]) - len(kept[split]) for split in raw},
        "conflicting_image_hashes": sorted(conflicts),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2))
    print(json.dumps({key: value for key, value in report.items() if key != "kept_ids"}, indent=2))
    print(f"Manifest written: {output}")


if __name__ == "__main__":
    main()
