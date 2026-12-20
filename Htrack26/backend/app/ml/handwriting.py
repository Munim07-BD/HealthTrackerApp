"""Handwritten medicine-name recognizer (CRNN + CTC), trained on the Bangladeshi
prescription word datasets (Doctor's Handwritten Prescription BD, RxHandBD).

This module is shared by the training script (ml/handwriting_ocr/train.py) and
the backend, so an image is prepared exactly the same way in both places. It only
needs numpy and Pillow at import time; onnxruntime is loaded when the model is.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

HEIGHT = 48
WIDTH = 192
# Lower-case: handwriting rarely tells "C" from "c"; names are shown in their
# canonical spelling from the lexicon. Index 0 is the CTC blank.
CHARSET = " %()-./0123456789?abcdefghijklmnopqrstuvwxyz"
BLANK = 0
CHAR_TO_INDEX = {ch: i + 1 for i, ch in enumerate(CHARSET)}

MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_PATH = MODEL_DIR / "rx_handwriting.onnx"
LEXICON_PATH = MODEL_DIR / "rx_lexicon.json"


# --- preprocessing ------------------------------------------------------------------

def _otsu(values: np.ndarray) -> float:
    hist, edges = np.histogram(values, bins=64, range=(0.0, 1.0))
    centres = (edges[:-1] + edges[1:]) / 2
    weight = np.cumsum(hist)
    total = weight[-1]
    mean = np.cumsum(hist * centres)
    between = (mean[-1] * weight - mean * total) ** 2 / np.maximum(weight * (total - weight), 1e-9)
    return float(centres[int(np.argmax(between))])


def _ink_box(gray: np.ndarray) -> tuple[int, int, int, int] | None:
    """Bounding box of the dark strokes, ignoring stray specks at the edges."""
    ink = gray < min(_otsu(gray), 0.75)
    ys, xs = np.nonzero(ink)
    if len(xs) < 12:
        return None
    x0, x1 = np.percentile(xs, [0.5, 99.5]).astype(int)
    y0, y1 = np.percentile(ys, [0.5, 99.5]).astype(int)
    pad = 3
    h, w = gray.shape
    return max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad + 1, w), min(y1 + pad + 1, h)


def preprocess(image: Image.Image, *, stretch: float = 1.0) -> np.ndarray:
    """Turn one handwritten word into a (1, HEIGHT, WIDTH) float32 array, ink = 1."""
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, "white")
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    gray_img = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1)
    gray = np.asarray(gray_img, dtype=np.float32) / 255.0
    box = _ink_box(gray)
    if box is not None:
        gray_img = gray_img.crop(box)
    w, h = gray_img.size
    new_w = max(8, min(WIDTH, int(round(w * HEIGHT / max(h, 1) * stretch))))
    resized = gray_img.resize((new_w, HEIGHT), Image.BILINEAR)
    canvas = np.ones((HEIGHT, WIDTH), dtype=np.float32)
    canvas[:, :new_w] = np.asarray(resized, dtype=np.float32) / 255.0
    # Normalise contrast so faint ballpoint and thick marker look alike.
    lo, hi = np.percentile(canvas[:, :new_w], [2, 98])
    if hi - lo > 0.05:
        canvas[:, :new_w] = np.clip((canvas[:, :new_w] - lo) / (hi - lo), 0, 1)
    return (1.0 - canvas)[None, :, :]


def encode(text: str) -> list[int]:
    return [CHAR_TO_INDEX[ch] for ch in normalise(text) if ch in CHAR_TO_INDEX]


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


# --- decoding -----------------------------------------------------------------------

def greedy_decode(probs: np.ndarray) -> tuple[str, float]:
    """probs: (T, classes) softmax output. Returns text and a 0..1 confidence."""
    best = probs.argmax(axis=1)
    chars: list[str] = []
    scores: list[float] = []
    previous = BLANK
    for t, index in enumerate(best):
        if index != BLANK and index != previous:
            chars.append(CHARSET[index - 1])
            scores.append(float(probs[t, index]))
        previous = index
    confidence = float(np.exp(np.mean(np.log(np.maximum(scores, 1e-6))))) if scores else 0.0
    return "".join(chars).strip(), confidence


def edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class LexiconMatch:
    name: str
    generic: str | None
    distance: int
    similarity: float


class Lexicon:
    """Known medicine names (brand -> generic where the dataset gives it)."""

    def __init__(self, entries: dict[str, str | None]):
        self.entries = entries
        self._keys = {normalise(name): name for name in entries}

    @classmethod
    def load(cls, path: Path = LEXICON_PATH) -> "Lexicon":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls({item["name"]: item.get("generic") for item in data["medicines"]})

    def match(self, text: str, *, max_ratio: float = 0.34) -> LexiconMatch | None:
        """Closest known name if it is within max_ratio edits per character."""
        query = normalise(text)
        if len(query) < 2:
            return None
        if query in self._keys:
            name = self._keys[query]
            return LexiconMatch(name, self.entries[name], 0, 1.0)
        best: tuple[int, str] | None = None
        for key, name in self._keys.items():
            if abs(len(key) - len(query)) > max(2, len(query) // 2):
                continue
            distance = edit_distance(query, key)
            if best is None or distance < best[0]:
                best = (distance, name)
        if best is None:
            return None
        distance, name = best
        longest = max(len(query), len(normalise(name)))
        if distance > max_ratio * longest:
            return None
        return LexiconMatch(name, self.entries[name], distance, 1 - distance / longest)


# --- inference ----------------------------------------------------------------------

@dataclass(frozen=True)
class WordReading:
    text: str
    confidence: float
    match: LexiconMatch | None


class HandwritingRecognizer:
    def __init__(self, model_path: Path = MODEL_PATH, lexicon_path: Path = LEXICON_PATH):
        import onnxruntime  # noqa: PLC0415 - optional, only when the model is used

        self.session = onnxruntime.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.lexicon = Lexicon.load(lexicon_path)

    def read_words(self, images: list[Image.Image]) -> list[WordReading]:
        if not images:
            return []
        batch = np.stack([preprocess(image) for image in images]).astype(np.float32)
        probs = self.session.run(None, {self.input_name: batch})[0]  # (N, T, classes)
        readings = []
        for row in probs:
            text, confidence = greedy_decode(row)
            readings.append(WordReading(text, confidence, self.lexicon.match(text)))
        return readings


def model_available() -> bool:
    return MODEL_PATH.exists() and LEXICON_PATH.exists()


@lru_cache(maxsize=1)
def recognizer() -> HandwritingRecognizer:
    return HandwritingRecognizer()
