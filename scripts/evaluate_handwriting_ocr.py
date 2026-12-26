"""Paired baseline-vs-fine-tuned TrOCR evaluation on the exact same test rows."""

import gc
import json
import os
from pathlib import Path

from transformers import TrOCRProcessor, VisionEncoderDecoderModel

from train_handwriting_ocr import BASE, MAXLEN, NEVAL, OUT, evaluate, rows


def configure(model, processor):
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id or processor.tokenizer.bos_token_id
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.eos_token_id = processor.tokenizer.eos_token_id
    model.config.max_length = MAXLEN
    model.eval()
    return model


def main():
    test_rows = rows("test", NEVAL)
    processor = TrOCRProcessor.from_pretrained(BASE, use_fast=False)
    base = configure(VisionEncoderDecoderModel.from_pretrained(BASE), processor)
    baseline = evaluate(base, processor, test_rows)
    del base
    gc.collect()

    tuned = configure(VisionEncoderDecoderModel.from_pretrained(OUT), processor)
    fine_tuned = evaluate(tuned, processor, test_rows)
    report = {
        "base_model": BASE,
        "fine_tuned_model": str(OUT),
        "split": "test",
        "samples_per_model": len(test_rows),
        "shuffle_seed": 20261223,
        "baseline_test": baseline,
        "fine_tuned_test": fine_tuned,
        "paired_comparison": True,
        "clinical_approval": False,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = Path(os.getenv("OCR_EVAL_OUTPUT", str(OUT / "paired_evaluation.json")))
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in {"baseline_test", "fine_tuned_test"}}, indent=2
        )
    )
    print("baseline", {k: baseline[k] for k in ("samples", "cer", "wer", "exact_match")})
    print("fine_tuned", {k: fine_tuned[k] for k in ("samples", "cer", "wer", "exact_match")})
    print("report", path)


if __name__ == "__main__":
    main()
