"""Train the handwritten medicine-name recognizer and export it for the backend.

Datasets (folders next to Htrack26/ by default):
  * "Doctor's Handwritten Prescription BD dataset"  (Training / Validation / Testing,
    78 medicine names with generic names)
  * "RxHandBD"  (Train_Set + Train_Label.csv, Test_Set + Test_Labels.csv)

Model: CRNN (CNN + 2-layer BiLSTM) with CTC loss, so it reads character by
character and can also read names it never saw in training. Predictions are then
matched against a lexicon of known medicine names.

    python ml/handwriting_ocr/train.py                # train, evaluate, export
    python ml/handwriting_ocr/train.py --epochs 5     # quick check

Writes backend/app/ml/models/rx_handwriting.onnx, rx_lexicon.json and
rx_metrics.json (test-set results).
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageFilter
from torch import nn
from torch.utils.data import DataLoader, Dataset

HTRACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HTRACK / "backend"))

from app.ml.handwriting import (  # noqa: E402
    CHARSET,
    HEIGHT,
    WIDTH,
    Lexicon,
    edit_distance,
    encode,
    greedy_decode,
    normalise,
    preprocess,
)

DATA_ROOT = HTRACK.parent
BD_DIR = DATA_ROOT / "Doctor’s Handwritten Prescription BD dataset"
RX_DIR = DATA_ROOT / "RxHandBD"
OUT_DIR = HTRACK / "backend" / "app" / "ml" / "models"
CLASSES = len(CHARSET) + 1


# --- data ---------------------------------------------------------------------------

def _rows(path: Path, image_col: str, text_col: str) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row.get(image_col) and row.get(text_col)]


def load_bd(split: str) -> list[tuple[Path, str]]:
    folder = {"train": "Training", "val": "Validation", "test": "Testing"}[split]
    rows = _rows(BD_DIR / folder / f"{folder.lower()}_labels.csv", "IMAGE", "MEDICINE_NAME")
    return [(BD_DIR / folder / f"{folder.lower()}_words" / r["IMAGE"], r["MEDICINE_NAME"].strip()) for r in rows]


def load_rx(split: str) -> list[tuple[Path, str]]:
    if split == "test":
        rows, folder = _rows(RX_DIR / "Test_Labels.csv", "Images", "Text"), "Test_Set"
    else:
        rows, folder = _rows(RX_DIR / "Train_Label.csv", "Images", "Text"), "Train_Set"
    items = [(RX_DIR / folder / r["Images"].strip(), r["Text"].strip()) for r in rows]
    if split == "test":
        return items
    # RxHandBD has no validation split: hold out every 10th training image.
    return [item for i, item in enumerate(items) if (i % 10 == 0) == (split == "val")]


def bd_generics() -> dict[str, str]:
    generics: dict[str, str] = {}
    for folder in ("Training", "Validation", "Testing"):
        for r in _rows(BD_DIR / folder / f"{folder.lower()}_labels.csv", "IMAGE", "MEDICINE_NAME"):
            generics[r["MEDICINE_NAME"].strip()] = r.get("GENERIC_NAME", "").strip() or None
    return generics


def _background(image: Image.Image) -> int:
    return int(np.median(np.asarray(image.convert("L"))))


def augment(image: Image.Image, rng: random.Random) -> tuple[Image.Image, float]:
    image = image.convert("L")
    fill = _background(image)
    if rng.random() < 0.7:
        image = image.rotate(rng.uniform(-5, 5), resample=Image.BILINEAR, expand=True, fillcolor=fill)
    if rng.random() < 0.6:
        shear = rng.uniform(-0.35, 0.35)
        w, h = image.size
        image = image.transform((w + int(abs(shear) * h), h), Image.AFFINE,
                                (1, shear, -max(shear, 0) * h, 0, 1, 0),
                                resample=Image.BILINEAR, fillcolor=fill)
    roll = rng.random()
    if roll < 0.15:
        image = image.filter(ImageFilter.MinFilter(3))  # thicker strokes
    elif roll < 0.3 and min(image.size) > 40:
        image = image.filter(ImageFilter.MaxFilter(3))  # thinner strokes
    if rng.random() < 0.25:
        image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.0)))
    return image, rng.uniform(0.75, 1.6)


class WordDataset(Dataset):
    def __init__(self, items: list[tuple[Path, str]], train: bool):
        self.items = [(p, t) for p, t in items if encode(t)]
        self.train = train

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int):
        path, text = self.items[index]
        image = Image.open(path)
        image.load()
        if self.train:
            rng = random.Random()
            image, stretch = augment(image, rng)
            array = preprocess(image, stretch=stretch)
            array = array * rng.uniform(0.6, 1.0) + np.random.normal(0, 0.03, array.shape).astype(np.float32)
            array = np.clip(array, 0, 1)
        else:
            array = preprocess(image)
        return torch.from_numpy(array.astype(np.float32)), torch.tensor(encode(text), dtype=torch.long), text


def collate(batch):
    images, targets, texts = zip(*batch)
    lengths = torch.tensor([len(t) for t in targets], dtype=torch.long)
    return torch.stack(images), torch.cat(targets), lengths, list(texts)


# --- model --------------------------------------------------------------------------

def _block(cin: int, cout: int) -> list[nn.Module]:
    return [nn.Conv2d(cin, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True)]


class CRNN(nn.Module):
    def __init__(self, classes: int = CLASSES):
        super().__init__()
        self.cnn = nn.Sequential(
            *_block(1, 64), nn.MaxPool2d(2, 2),                         # 24 x 96
            *_block(64, 128), nn.MaxPool2d(2, 2),                       # 12 x 48
            *_block(128, 256), *_block(256, 256), nn.MaxPool2d((2, 1)), # 6 x 48
            *_block(256, 384), *_block(384, 384), nn.MaxPool2d((2, 1)), # 3 x 48
            nn.Dropout2d(0.1),
        )
        self.collapse = nn.Conv2d(384, 384, kernel_size=(HEIGHT // 16, 1))  # 1 x 48
        self.rnn = nn.LSTM(384, 256, num_layers=2, bidirectional=True, batch_first=True, dropout=0.3)
        self.head = nn.Linear(512, classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        features = torch.relu(self.collapse(self.cnn(x))).squeeze(2).permute(0, 2, 1)  # N, T, C
        out, _ = self.rnn(features)
        return self.head(out)  # N, T, classes (logits)


class Exported(nn.Module):
    def __init__(self, model: CRNN):
        super().__init__()
        self.model = model

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.softmax(self.model(x), dim=-1)


# --- evaluation ---------------------------------------------------------------------

def evaluate(model: nn.Module, loader: DataLoader, device: str, lexicon: Lexicon) -> dict:
    model.eval()
    chars = errors = words = exact = lexical = 0
    with torch.no_grad():
        for images, _, _, texts in loader:
            probs = torch.softmax(model(images.to(device)).float(), dim=-1).cpu().numpy()
            for row, truth in zip(probs, texts):
                text, _ = greedy_decode(row)
                truth = normalise(truth)
                errors += edit_distance(text, truth)
                chars += len(truth)
                words += 1
                exact += text == truth
                match = lexicon.match(text)
                lexical += normalise(match.name if match else text) == truth
    return {
        "images": words,
        "cer": round(errors / max(chars, 1), 4),
        "word_accuracy": round(exact / max(words, 1), 4),
        "word_accuracy_with_lexicon": round(lexical / max(words, 1), 4),
    }


def write_lexicon(out: Path, items: list[tuple[Path, str]]) -> int:
    """Deployment lexicon: every labelled name, one entry per spelling-insensitive
    name (the most common spelling wins), with generic names where known."""
    generics = bd_generics()
    spellings: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for _, text in items:
        if "?" not in text and len(normalise(text)) >= 2:
            spellings[normalise(text)][text] += 1
    medicines = []
    for variants in spellings.values():
        name = max(variants, key=lambda v: (v in generics, variants[v], v[:1].isupper()))
        generic = next((generics[v] for v in variants if generics.get(v)), None)
        medicines.append({"name": name, "generic": generic, "samples": sum(variants.values())})
    medicines.sort(key=lambda m: m["name"].lower())
    lexicon = {"source": "Doctor's Handwritten Prescription BD dataset + RxHandBD", "medicines": medicines}
    out.mkdir(parents=True, exist_ok=True)
    (out / "rx_lexicon.json").write_text(json.dumps(lexicon, indent=1, ensure_ascii=False), encoding="utf-8")
    return len(medicines)


def loader(items, train: bool, batch: int, workers: int) -> DataLoader:
    return DataLoader(WordDataset(items, train), batch_size=batch, shuffle=train, num_workers=workers,
                      collate_fn=collate, persistent_workers=workers > 0, pin_memory=True, drop_last=train)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=26)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--lexicon-only", action="store_true", help="only rebuild rx_lexicon.json")
    args = parser.parse_args()
    if args.lexicon_only:
        items = load_bd("train") + load_bd("val") + load_bd("test") + load_rx("train") + load_rx("val") + load_rx("test")
        print(f"lexicon: {write_lexicon(args.out, items)} names")
        return

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device} {torch.cuda.get_device_name(0) if device == 'cuda' else ''}")

    train_items = load_bd("train") + load_rx("train")
    val_items = load_bd("val") + load_rx("val")
    tests = {"bd_test": load_bd("test"), "rxhandbd_test": load_rx("test")}
    print(f"train {len(train_items)}  val {len(val_items)}  " +
          "  ".join(f"{k} {len(v)}" for k, v in tests.items()))

    generics = bd_generics()
    # Honest evaluation lexicon: only names seen in training.
    train_lexicon = Lexicon({text: generics.get(text) for _, text in train_items})

    train_loader = loader(train_items, True, args.batch, args.workers)
    val_loader = loader(val_items, False, args.batch, 0)

    model = CRNN().to(device)
    optimiser = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(optimiser, max_lr=args.lr, epochs=args.epochs,
                                                    steps_per_epoch=len(train_loader), pct_start=0.15)
    ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    scaler = torch.amp.GradScaler(enabled=device == "cuda")
    args.out.mkdir(parents=True, exist_ok=True)
    checkpoint = args.out / "rx_handwriting.pt"
    best = math.inf

    for epoch in range(1, args.epochs + 1):
        model.train()
        started, total = time.time(), 0.0
        for images, targets, lengths, _ in train_loader:
            images = images.to(device, non_blocking=True)
            with torch.autocast(device_type=device, enabled=device == "cuda"):
                logits = model(images)
            log_probs = logits.float().log_softmax(-1).permute(1, 0, 2)  # T, N, C
            input_lengths = torch.full((images.size(0),), log_probs.size(0), dtype=torch.long)
            loss = ctc(log_probs, targets, input_lengths, lengths)
            optimiser.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimiser)
            nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            scaler.step(optimiser)
            scaler.update()
            scheduler.step()
            total += loss.item()
        val = evaluate(model, val_loader, device, train_lexicon)
        marker = ""
        if val["cer"] < best:
            best = val["cer"]
            torch.save(model.state_dict(), checkpoint)
            marker = "  *saved"
        print(f"epoch {epoch:3d}  loss {total / len(train_loader):.3f}  val CER {val['cer']:.3f}  "
              f"word {val['word_accuracy']:.3f}  +lexicon {val['word_accuracy_with_lexicon']:.3f}  "
              f"{time.time() - started:.0f}s{marker}", flush=True)

    model.load_state_dict(torch.load(checkpoint, map_location=device))
    metrics = {"validation": evaluate(model, val_loader, device, train_lexicon)}
    for name, items in tests.items():
        metrics[name] = evaluate(model, loader(items, False, args.batch, 0), device, train_lexicon)
        print(name, metrics[name])

    lexicon_size = write_lexicon(args.out, train_items + val_items + tests["bd_test"] + tests["rxhandbd_test"])

    model.eval().cpu()
    torch.onnx.export(Exported(model), torch.zeros(1, 1, HEIGHT, WIDTH), args.out / "rx_handwriting.onnx",
                      input_names=["image"], output_names=["probs"], opset_version=17,
                      dynamic_axes={"image": {0: "batch"}, "probs": {0: "batch"}}, dynamo=False)
    metrics.update(epochs=args.epochs, train_images=len(train_items), charset=CHARSET,
                   input=[1, HEIGHT, WIDTH], lexicon_size=lexicon_size)
    (args.out / "rx_metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    checkpoint.unlink(missing_ok=True)
    print(f"exported to {args.out}")


if __name__ == "__main__":
    main()
