"""Train a closed-vocabulary medicine-word candidate classifier; never clinical OCR."""

import io
import json
import os
import random
import time
from pathlib import Path
import lance
import numpy as np
import torch
from PIL import Image, ImageEnhance, ImageOps
from torch import nn
from torch.utils.data import Dataset, DataLoader

ROOT = Path(
    os.getenv("OCR_DATA_ROOT", "/home/ubuntu/ease-health-work/training-data/doctor-prescription-bd/data")
)
MANIFEST = Path(os.getenv("OCR_DEDUP_MANIFEST", "artifacts/ocr-data-audit/handwriting-ocr-dedup.json"))
OUT = Path(os.getenv("CANDIDATE_MODEL_OUTPUT", "artifacts/ease-health-medicine-candidate-cnn"))
SIZE = (192, 64)
torch.set_num_threads(int(os.getenv("TRAIN_THREADS", "4")))
random.seed(20261223)
np.random.seed(20261223)
torch.manual_seed(20261223)


def load(split):
    allowed = set(json.loads(MANIFEST.read_text())["kept_ids"][split])
    rows = (
        lance.dataset(str(ROOT / f"{split}.lance"))
        .to_table(columns=["id", "image", "medicine_name"])
        .to_pylist()
    )
    return [r for r in rows if r["id"] in allowed]


class Words(Dataset):
    def __init__(self, rows, labels, augment=False):
        self.rows, self.labels, self.augment = rows, labels, augment

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        im = Image.open(io.BytesIO(r["image"])).convert("L")
        im = ImageOps.pad(im, SIZE, color=255, centering=(0.5, 0.5))
        if self.augment:
            im = im.rotate(random.uniform(-4, 4), fillcolor=255)
            if random.random() < 0.35:
                im = ImageEnhance.Contrast(im).enhance(random.uniform(0.8, 1.2))
        x = np.asarray(im, dtype=np.float32) / 127.5 - 1
        return torch.from_numpy(x.copy()).unsqueeze(0), self.labels[r["medicine_name"]]


class Net(nn.Module):
    def __init__(self, n):
        super().__init__()
        layers = []
        c = 1
        for o in (32, 64, 128, 192):
            layers += [
                nn.Conv2d(c, o, 3, padding=1, bias=False),
                nn.BatchNorm2d(o),
                nn.ReLU(inplace=True),
                nn.MaxPool2d(2),
            ]
            c = o
        self.features = nn.Sequential(*layers)
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(192, 256),
            nn.GELU(),
            nn.Dropout(0.35),
            nn.Linear(256, n),
        )

    def forward(self, x):
        return self.head(self.features(x))


def metrics(model, loader):
    model.eval()
    correct = top3 = top5 = total = 0
    with torch.inference_mode():
        for x, y in loader:
            k = model(x).topk(5, dim=1).indices
            correct += (k[:, 0] == y).sum().item()
            top3 += (k[:, :3] == y[:, None]).any(1).sum().item()
            top5 += (k == y[:, None]).any(1).sum().item()
            total += len(y)
    return {"samples": total, "top1": correct / total, "top3": top3 / total, "top5": top5 / total}


def main():
    if not MANIFEST.is_file():
        raise FileNotFoundError(MANIFEST)
    train, valid, test = (load(s) for s in ("train", "validation", "test"))
    labels = {name: i for i, name in enumerate(sorted({r["medicine_name"] for r in train}))}
    if any(r["medicine_name"] not in labels for split in (valid, test) for r in split):
        raise ValueError("Validation/test contains a class absent from training.")

    def loader(rows, aug=False):
        return DataLoader(Words(rows, labels, aug), batch_size=32, shuffle=aug, num_workers=0)

    tr, va, te = loader(train, True), loader(valid), loader(test)
    model = Net(len(labels))
    opt = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.01)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.05)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="max", factor=0.5, patience=2)
    OUT.mkdir(parents=True, exist_ok=True)
    best = 0.0
    stale = 0
    history = []
    for epoch in range(1, int(os.getenv("CANDIDATE_EPOCHS", "25")) + 1):
        model.train()
        total = 0.0
        started = time.time()
        for x, y in tr:
            opt.zero_grad(set_to_none=True)
            loss = loss_fn(model(x), y)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total += loss.item() * len(y)
        val = metrics(model, va)
        scheduler.step(val["top1"])
        record = {
            "epoch": epoch,
            "train_loss": total / len(train),
            "validation": val,
            "seconds": round(time.time() - started, 1),
            "lr": opt.param_groups[0]["lr"],
        }
        history.append(record)
        print(json.dumps(record), flush=True)
        if val["top1"] > best:
            best = val["top1"]
            stale = 0
            torch.save(
                {"state_dict": model.state_dict(), "labels": labels, "input_size": SIZE}, OUT / "model.pt"
            )
        else:
            stale += 1
        if stale >= 7:
            break
    ck = torch.load(OUT / "model.pt", map_location="cpu", weights_only=False)
    model.load_state_dict(ck["state_dict"])
    report = {
        "dataset": "Kaggle Doctor's Handwritten Prescription BD via Vishnu1186/handwriting-ocr",
        "counts": {"train": len(train), "validation": len(valid), "test": len(test)},
        "classes": len(labels),
        "best_validation_top1": best,
        "test": metrics(model, te),
        "clinical_approval": False,
        "history": history,
    }
    (OUT / "labels.json").write_text(json.dumps(labels, indent=2))
    (OUT / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "history"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
