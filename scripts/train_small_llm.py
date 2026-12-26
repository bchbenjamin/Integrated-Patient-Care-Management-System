"""CPU LoRA fine-tuning on synthetic administrative-safety examples only."""

from __future__ import annotations
import os
from pathlib import Path
import torch
from datasets import load_dataset
from peft import LoraConfig, get_peft_model
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForLanguageModeling,
    Trainer,
    TrainingArguments,
)

BASE_MODEL = os.getenv("BASE_MODEL", "HuggingFaceTB/SmolLM2-135M-Instruct")
DATA_DIR = Path(os.getenv("TRAINING_DATA_DIR", "training-data/synthetic"))
OUT = Path(os.getenv("MODEL_OUTPUT_DIR", "artifacts/ease-health-smollm2-135m"))
MAX_LENGTH = int(os.getenv("TRAIN_MAX_LENGTH", "384"))
torch.set_num_threads(int(os.getenv("TRAIN_THREADS", "12")))


def main():
    if not (DATA_DIR / "train.jsonl").exists():
        raise SystemExit("Generate synthetic data first: python scripts/generate_synthetic_ai_dataset.py")
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    raw = load_dataset(
        "json",
        data_files={
            "train": str(DATA_DIR / "train.jsonl"),
            "validation": str(DATA_DIR / "validation.jsonl"),
        },
    )

    def render(batch):
        return {"text": [tokenizer.apply_chat_template(m, tokenize=False) for m in batch["messages"]]}

    rendered = raw.map(render, batched=True, remove_columns=raw["train"].column_names)

    def tokenize(batch):
        return tokenizer(batch["text"], truncation=True, max_length=MAX_LENGTH)

    tokenized = rendered.map(tokenize, batched=True, remove_columns=["text"])
    model = AutoModelForCausalLM.from_pretrained(BASE_MODEL, torch_dtype=torch.float32)
    model.config.use_cache = False
    config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, config)
    model.print_trainable_parameters()
    args = TrainingArguments(
        output_dir=str(OUT / "checkpoints"),
        num_train_epochs=float(os.getenv("TRAIN_EPOCHS", "2")),
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        weight_decay=0.01,
        warmup_ratio=0.05,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        logging_steps=5,
        report_to="none",
        use_cpu=True,
        dataloader_num_workers=0,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        seed=20261223,
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["validation"],
        data_collator=DataCollatorForLanguageModeling(tokenizer, mlm=False),
    )
    result = trainer.train()
    metrics = trainer.evaluate()
    adapter_dir = OUT / "adapter"
    trainer.model.save_pretrained(adapter_dir)
    tokenizer.save_pretrained(adapter_dir)
    merged = trainer.model.merge_and_unload()
    merged_dir = OUT / "merged"
    merged.save_pretrained(merged_dir, safe_serialization=True)
    tokenizer.save_pretrained(merged_dir)
    trainer.save_metrics("train", result.metrics)
    trainer.save_metrics("eval", metrics)
    print({"train": result.metrics, "eval": metrics, "merged_model": str(merged_dir)})


if __name__ == "__main__":
    main()
