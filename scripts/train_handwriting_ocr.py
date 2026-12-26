import io
import hashlib
import json
import os
import random
import re
from pathlib import Path
import lance
import torch
from PIL import Image
from jiwer import cer, wer
from torch.utils.data import Dataset
from transformers import TrOCRProcessor, VisionEncoderDecoderModel, Trainer, TrainingArguments

ROOT = Path(
    os.getenv("OCR_DATA_ROOT", "/home/ubuntu/ease-health-work/training-data/doctor-prescription-bd/data")
)
BASE = os.getenv("OCR_BASE_MODEL", "microsoft/trocr-small-handwritten")
MODEL_REVISION = os.getenv("OCR_BASE_REVISION", "b4648cfa171985a6745f37ddd637e98c0da958ac")
OUT = Path(os.getenv("OCR_MODEL_OUTPUT", "artifacts/ease-health-trocr-small"))
NTRAIN = int(os.getenv("OCR_TRAIN_LIMIT", "2000"))
NEVAL = int(os.getenv("OCR_EVAL_LIMIT", "200"))
NEPOCHS = int(os.getenv("OCR_EPOCHS", "3"))
MAXLEN = 24
torch.set_num_threads(int(os.getenv("TRAIN_THREADS", "4")))


def rows(split, limit):
    manifest_path = Path(
        os.getenv(
            "OCR_DEDUP_MANIFEST",
            "artifacts/ocr-data-audit/handwriting-ocr-dedup.json",
        )
    )
    if not manifest_path.is_file():
        raise FileNotFoundError("OCR deduplication manifest is required before training/evaluation.")
    manifest = json.loads(manifest_path.read_text())
    allowed = set(manifest["kept_ids"][split])
    values = (
        lance.dataset(str(ROOT / f"{split}.lance"))
        .to_table(columns=["id", "image", "medicine_name"])
        .to_pylist()
    )
    values = [row for row in values if row["id"] in allowed]
    if not values:
        raise RuntimeError(f"No deduplicated rows remain for split {split}.")
    random.Random(20261223).shuffle(values)
    return values[:limit]


class Words(Dataset):
    def __init__(self, values, proc):
        self.values, self.proc = values, proc

    def __len__(self):
        return len(self.values)

    def __getitem__(self, i):
        row = self.values[i]
        image = Image.open(io.BytesIO(row["image"])).convert("RGB")
        pixels = self.proc(images=image, return_tensors="pt").pixel_values.squeeze(0)
        labels = self.proc.tokenizer(
            row["medicine_name"].strip(),
            max_length=MAXLEN,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        ).input_ids.squeeze(0)
        labels[labels == self.proc.tokenizer.pad_token_id] = -100
        return {"pixel_values": pixels, "labels": labels}


def collate(items):
    return {
        "pixel_values": torch.stack([x["pixel_values"] for x in items]),
        "labels": torch.stack([x["labels"] for x in items]),
    }


def norm(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def evaluate(model, processor, values):
    model.eval()
    predictions = []
    references = []
    for start in range(0, len(values), 8):
        batch = values[start : start + 8]
        images = [Image.open(io.BytesIO(r["image"])).convert("RGB") for r in batch]
        pixels = processor(images=images, return_tensors="pt").pixel_values
        with torch.inference_mode():
            tokens = model.generate(
                pixels,
                max_new_tokens=MAXLEN,
                num_beams=2,
                early_stopping=True,
                no_repeat_ngram_size=2,
                length_penalty=0.8,
            )
        predictions.extend(processor.batch_decode(tokens, skip_special_tokens=True))
        references.extend(r["medicine_name"] for r in batch)
    pred = [norm(x) for x in predictions]
    ref = [norm(x) for x in references]
    return {
        "samples": len(ref),
        "cer": cer(ref, pred),
        "wer": wer(ref, pred),
        "exact_match": sum(a == b for a, b in zip(ref, pred)) / max(1, len(ref)),
        "examples": [{"reference": r, "prediction": p} for r, p in list(zip(references, predictions))[:20]],
    }


def main():
    processor = TrOCRProcessor.from_pretrained(
        BASE,
        revision=MODEL_REVISION,
        use_fast=False,
        local_files_only=True,
        trust_remote_code=False,
    )
    model = VisionEncoderDecoderModel.from_pretrained(
        BASE,
        revision=MODEL_REVISION,
        local_files_only=True,
        trust_remote_code=False,
    )
    if getattr(processor, "chat_template", None) is not None:
        raise RuntimeError("Unexpected TrOCR chat template; refusing unsafe processor serialization.")
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id or processor.tokenizer.bos_token_id
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.eos_token_id = processor.tokenizer.eos_token_id
    model.config.use_cache = False
    model.generation_config.decoder_start_token_id = model.config.decoder_start_token_id
    model.generation_config.pad_token_id = model.config.pad_token_id
    model.generation_config.eos_token_id = model.config.eos_token_id
    model.generation_config.max_length = MAXLEN
    model.generation_config.num_beams = 2
    model.generation_config.early_stopping = True
    train = rows("train", NTRAIN)
    valid = rows("validation", NEVAL)
    test = rows("test", NEVAL)
    baseline = evaluate(model, processor, test)
    args = TrainingArguments(
        output_dir=str(OUT / "checkpoints"),
        num_train_epochs=NEPOCHS,
        per_device_train_batch_size=4,
        per_device_eval_batch_size=4,
        gradient_accumulation_steps=2,
        learning_rate=5e-5,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        logging_steps=20,
        report_to="none",
        use_cpu=True,
        dataloader_num_workers=0,
        remove_unused_columns=False,
        seed=20261223,
        data_seed=20261223,
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=Words(train, processor),
        eval_dataset=Words(valid, processor),
        data_collator=collate,
    )
    train_result = trainer.train()
    validation = trainer.evaluate()
    trainer.model.config.use_cache = True
    final = evaluate(trainer.model, processor, test)
    trainer.save_model(str(OUT))
    processor.save_pretrained(str(OUT))
    result = {
        "baseline_test": baseline,
        "train": train_result.metrics,
        "validation": validation,
        "fine_tuned_test": final,
        "train_samples": len(train),
        "validation_samples": len(valid),
        "test_samples": len(test),
        "base_model": BASE,
        "dataset": "Vishnu1186/handwriting-ocr (Kaggle Doctors Handwritten Prescription BD; ODbL)",
        "dedup_manifest_sha256": hashlib.sha256(
            Path(
                os.getenv("OCR_DEDUP_MANIFEST", "artifacts/ocr-data-audit/handwriting-ocr-dedup.json")
            ).read_bytes()
        ).hexdigest(),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
