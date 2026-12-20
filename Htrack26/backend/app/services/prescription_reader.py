"""Read medicines from a photo of a prescription - typed or handwritten - offline.

* Every text line is found by the offline RapidOCR engine, which also reads print.
  Typed lines are taken from that reading; handwritten lines are cut into words
  and read by the handwriting model trained on the Bangladeshi prescription datasets.
* A single cropped word is read by both engines.
* Names are looked up in the BD Medicines catalog (21k products, 1.7k generics) and
  the handwriting-dataset names; the dosage form, strength, dose pattern (1+0+1),
  frequency, meal timing and duration on the line pick the exact product.
* Pictures that are not prescriptions (diagrams, charts, photos) are refused.

Nothing is stored: the image is processed in memory and the user confirms the result.
"""

from __future__ import annotations

import logging
import re
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.core.exceptions import PayloadTooLargeError, ServiceUnavailableError, UnprocessableError
from app.ml import handwriting, medicines
from app.ml.medicines import LineInfo, NameHit, parse_line

logger = logging.getLogger(__name__)

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_SIDE = 2000
# Words in the RxHandBD labels that are dosage forms, lab tests or instructions,
# not medicine names. They are still read, just not listed as medicines.
NOT_MEDICINES = {
    "tab", "tablet", "tablets", "cap", "capsule", "capsules", "syp", "syrup",
    "inj", "injection", "supp", "drop", "drops", "gel", "cream", "oint", "susp", "sachet",
    "mg", "ml", "gm", "rx", "diet", "normal", "diabetic", "protein", "high", "low", "plus", "food",
    "cbc", "crp", "ecg", "esr", "rbs", "fbs", "rbc", "tpc", "ppi", "acpr", "xray", "usg",
}
# Handwriting-model readings snapped to the dataset names.
MIN_SIMILARITY = 0.7
MIN_CONFIDENCE = 0.35
# On a full page, handwriting-dataset names that are not in the catalog must be closer.
PAGE_DATASET_SIMILARITY = 0.85
# On a full page, a handwritten line longer than this with no Tab./mg/1+0+1/days
# around a name is taken to be other writing, not a medicine line.
PAGE_LINE_MAX_WORDS_WITHOUT_CONTEXT = 3
# Catalog look-ups: fuzzy similarity needed for printed and for handwritten words.
PRINTED_FUZZY = 0.88
HANDWRITTEN_FUZZY = 0.82
NO_CONTEXT_SIMILARITY = 0.9   # a name with no Tab./mg/1+0+1 on its line must be (nearly) exact
SHORT_NAME_CONFIDENCE = 0.8   # names of <= 4 letters: exact, confident and with context
PRINTED_LINE_SCORE = 0.9      # RapidOCR is this sure: the line is print, not handwriting
# Is this a prescription at all? Prescriptions are mostly writing; diagrams, circuits,
# charts, icons and screenshots of drawings are mostly long straight lines, and in
# photos of other things little of the dark area is text.
MAX_LINE_ART = 0.7         # share of the strokes that lie in long straight lines
MIN_TEXT_COVERAGE = 0.3    # share of the other strokes that lie inside detected text
MAX_INK = 0.35             # share of the picture covered by strokes
# A single word with no detected text box is still accepted when it is clearly not
# line art and is read confidently.
WORD_MAX_LINE_ART = 0.45
WORD_MIN_CONFIDENCE = 0.75
WORD_MIN_CONFIDENCE_WITH_TEXT = 0.5
UNREADABLE = ("The writing in this image couldn't be read clearly. "
              "Try a sharper, well-lit photo of the prescription.")
NOT_A_PRESCRIPTION = ("This doesn't look like a prescription. Upload a clear photo of a prescription "
                      "or of one medicine name. Diagrams, charts and other "
                      "pictures can't be read.")
LAB_REPORT = ("This looks like a lab test report, not a prescription, so no medicines were read from it. "
              "Patients can save its test values under Medical Reports.")
DISCLAIMER = ("Reading prescriptions automatically can be wrong. Check every "
              "medicine, strength and dose against the original prescription and ask your doctor or "
              "pharmacist if unsure.")


def _open(content: bytes, content_type: str | None) -> Image.Image:
    if content_type not in ALLOWED_TYPES:
        raise UnprocessableError("Upload a JPG, PNG or WEBP photo of the prescription.")
    if len(content) > settings.max_upload_bytes:
        raise PayloadTooLargeError(f"File size exceeds the {settings.max_upload_mb} MB limit.")
    try:
        image = Image.open(BytesIO(content))
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise UnprocessableError("This file could not be opened as an image.") from exc
    if max(image.size) > MAX_SIDE:
        image.thumbnail((MAX_SIDE, MAX_SIDE))
    return image


def _long_runs(mask: np.ndarray, length: int) -> np.ndarray:
    """Pixels that belong to a horizontal run of at least `length` ink pixels."""
    h, w = mask.shape
    if length > w:
        return np.zeros_like(mask)
    csum = np.concatenate([np.zeros((h, 1), np.int32), np.cumsum(mask, axis=1, dtype=np.int32)], axis=1)
    full = (csum[:, length:] - csum[:, :-length]) == length  # a full run starts at this x
    starts = np.concatenate([np.zeros((h, 1), np.int32), np.cumsum(full, axis=1, dtype=np.int32)], axis=1)
    x = np.arange(w)
    last_start = w - length
    hi = np.minimum(x, last_start) + 1           # runs starting at or before x ...
    lo = np.minimum(np.maximum(0, x - length + 1), last_start + 1)  # ... and still reaching x
    return ((starts[:, hi] - starts[:, lo]) > 0) & mask


def _ink_layout(image: Image.Image) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """On a lighting-flattened copy (max side 800): the thin ink (strokes), the part of
    it in long straight lines, the solid dark areas (shadows, table edges, filled shapes),
    and the scale from the original image to the copy."""
    small = image.convert("L")
    scale = min(1.0, 800 / max(small.size))
    if scale < 1.0:
        small = small.resize((max(1, round(small.width * scale)), max(1, round(small.height * scale))))
    w, h = small.size
    background = (small.resize((max(w // 8, 4), max(h // 8, 4)), Image.BILINEAR)
                  .filter(ImageFilter.MaxFilter(3)).resize((w, h), Image.BILINEAR)
                  .filter(ImageFilter.GaussianBlur(2)))
    flat = np.asarray(small, dtype=np.float32) / np.maximum(np.asarray(background, dtype=np.float32), 1.0)
    ink = flat < 0.75
    thick = max(10, round(max(w, h) / 80))
    solid = _long_runs(ink, thick) & _long_runs(ink.T, thick).T
    strokes = ink & ~solid
    lines = _long_runs(strokes, max(25, int(w * 0.06))) | _long_runs(strokes.T, max(25, int(h * 0.06))).T
    return strokes, lines, solid, scale


def _check_is_prescription(image: Image.Image, text_boxes: list[tuple[float, float, float, float]]) -> dict:
    """Raise if the picture is clearly not writing (circuit, diagram, chart, photo).

    Returns the measurements, including whether text was found where the writing is."""
    strokes, lines, _, scale = _ink_layout(image)
    writing = strokes & ~lines
    total = int(strokes.sum())
    stats = {
        "ink": round(float(strokes.mean()), 3),
        "line_art": round(float(lines.sum()) / max(total, 1), 2),
    }
    if int(writing.sum()) < 30 or stats["ink"] > MAX_INK or stats["line_art"] > MAX_LINE_ART:
        raise UnprocessableError(NOT_A_PRESCRIPTION)
    inside = np.zeros_like(writing)
    for x0, y0, x1, y1 in text_boxes:
        inside[max(int(y0 * scale), 0):int(y1 * scale) + 1, max(int(x0 * scale), 0):int(x1 * scale) + 1] = True
    stats["text_coverage"] = round(float((writing & inside).sum()) / max(int(writing.sum()), 1), 2)
    return stats


def _word_ocr(image: Image.Image) -> tuple[list[tuple[float, float, float, float]], str, float]:
    """Text boxes, printed reading and its score for a small single-word image
    (enlarged and padded for the engine)."""
    from app.services.report_extraction import _rapid_ocr  # noqa: PLC0415 - optional engine

    factor = max(1.0, 96 / max(image.height, 1))
    big = image.resize((round(image.width * factor), round(image.height * factor))) if factor > 1 else image
    pad = 24
    fill = tuple(int(v) for v in np.median(np.asarray(big).reshape(-1, 3), axis=0))
    big = ImageOps.expand(big, border=pad, fill=fill)
    try:
        result, _ = _rapid_ocr()(np.asarray(big)[:, :, ::-1])
    except ServiceUnavailableError:
        return [], "", 0.0
    except Exception:  # noqa: BLE001 - the engine is only a helper here
        return [], "", 0.0
    boxes, texts, scores = [], [], []
    for box, text, score in result or []:
        xs = [(p[0] - pad) / factor for p in box]
        ys = [(p[1] - pad) / factor for p in box]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
        texts.append(str(text))
        scores.append(float(score))
    return boxes, " ".join(texts), (min(scores) if scores else 0.0)


def _is_single_word(image: Image.Image) -> bool:
    w, h = image.size
    return max(w, h) <= 500 and w / max(h, 1) < 7


def _multiple_text_rows(boxes: list[tuple[float, float, float, float]]) -> bool:
    """A thumbnail can contain a whole page. Separate text rows rule out a word crop."""
    return bool(boxes) and max(y0 for _, y0, _, _ in boxes) > min(y1 for _, _, _, y1 in boxes)


def _split_words(line: Image.Image) -> list[tuple[int, Image.Image]]:
    """Cut a text-line crop into words at wide vertical gaps in the ink."""
    gray = np.asarray(ImageOps.autocontrast(line.convert("L"), cutoff=1), dtype=np.float32) / 255.0
    h, w = gray.shape
    if w / max(h, 1) < 2.5:
        return [(0, line)]
    ink = (gray < min(handwriting._otsu(gray), 0.75)).sum(axis=0) > max(1, h * 0.02)
    gap_needed = max(4, int(h * 0.35))
    words, start, gap = [], None, 0
    for x, has_ink in enumerate(list(ink) + [False] * (gap_needed + 1)):
        if has_ink:
            if start is None:
                start = x
            gap = 0
        elif start is not None:
            gap += 1
            if gap >= gap_needed:
                end = min(x - gap + 1, w)
                if end - start >= max(4, h * 0.25):
                    words.append((start, line.crop((max(start - 2, 0), 0, min(end + 2, w), h))))
                start, gap = None, 0
    return words or [(0, line)]


def _detect_lines(image: Image.Image) -> list[tuple[list[Image.Image], str, float, tuple[int, int]]]:
    """Text rows of the page: the crops of each piece of text on the row, the printed
    reading of the whole row, its lowest printed score, and the row's position.
    Refuses pictures that are not prescriptions."""
    from app.services.report_extraction import _rapid_ocr  # noqa: PLC0415 - optional engine

    def bounds(box):
        xs, ys = zip(*box)
        return min(xs), min(ys), max(xs), max(ys)

    pixels = np.asarray(image)[:, :, ::-1]
    try:
        engine = _rapid_ocr()
        result, _ = engine(pixels)
        readings = {bounds(box): (str(text), float(score)) for box, text, score in result or []}
        if _check_is_prescription(image, list(readings))["text_coverage"] < MIN_TEXT_COVERAGE:
            # RapidOCR omits detected regions when its print recognizer cannot
            # transcribe them. Count those strokes and send their crops to the
            # handwriting model without treating a weak print guess as text.
            detected, _ = engine(pixels, use_rec=False, use_cls=False)
            for box in detected or []:
                readings.setdefault(bounds(box), ("", 0.0))
            if _check_is_prescription(image, list(readings))["text_coverage"] < MIN_TEXT_COVERAGE:
                raise UnprocessableError(NOT_A_PRESCRIPTION)
    except (ServiceUnavailableError, UnprocessableError):
        raise
    except Exception as exc:  # noqa: BLE001 - engine errors become a friendly message
        raise UnprocessableError("Unable to read this photo. Try a clearer, well-lit picture.") from exc
    pieces, covered = [], []
    for (left, top, right, bottom), (text, score) in readings.items():
        x0, y0, x1, y1 = int(left), int(top), int(right) + 1, int(bottom) + 1
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        pieces.append((x0, y0, x1, y1, text, score))
        covered.append((y0, y1))
    rows = _group_rows(image, pieces)
    rows += [([crop], "", 0.0, position) for crop, _, _, position in _uncovered_ink_rows(image, covered)]
    rows.sort(key=lambda row: row[3])
    return rows


def _group_rows(image: Image.Image, pieces: list[tuple]) -> list[tuple[list[Image.Image], str, float, tuple[int, int]]]:
    """Join text pieces on the same row ("Tab. Napa 500 mg" | "1+0+1" | "after meal"),
    but not across a wide gap (two-column prescription pads)."""
    max_gap = image.width * 0.3
    rows: list[list[tuple]] = []
    for piece in sorted(pieces, key=lambda p: (p[1] + p[3]) / 2):
        centre = (piece[1] + piece[3]) / 2
        placed = False
        for row in rows:
            top = min(p[1] for p in row)
            bottom = max(p[3] for p in row)
            near = min(abs(piece[0] - p[2]) for p in row) < max_gap or min(abs(p[0] - piece[2]) for p in row) < max_gap
            if top <= centre <= bottom and near:
                row.append(piece)
                placed = True
                break
        if not placed:
            rows.append([piece])
    out = []
    for row in rows:
        row.sort(key=lambda p: p[0])
        crops = [image.crop(p[:4]) for p in row]
        out.append((crops, " ".join(p[4] for p in row if p[4]), min(p[5] for p in row),
                    (min(p[1] for p in row), row[0][0])))
    return out


def _uncovered_ink_rows(image: Image.Image, covered: list[tuple[int, int]]):
    """Rows of handwriting the text detector missed, found from the page's ink profile."""
    gray = np.asarray(ImageOps.autocontrast(image.convert("L"), cutoff=1), dtype=np.float32) / 255.0
    ink = gray < min(handwriting._otsu(gray), 0.6)
    h, w = ink.shape
    row_has_ink = ink.sum(axis=1) > max(2, w * 0.002)
    bands, start = [], None
    for y, has in enumerate(list(row_has_ink) + [False]):
        if has and start is None:
            start = y
        elif not has and start is not None:
            if y - start >= 12:
                bands.append((start, y))
            start = None
    extra = []
    for y0, y1 in bands:
        overlap = sum(max(0, min(y1, c1) - max(y0, c0)) for c0, c1 in covered)
        if overlap > 0.4 * (y1 - y0):
            continue
        cols = np.nonzero(ink[y0:y1].sum(axis=0) > 0)[0]
        if len(cols) < 8:
            continue
        x0, x1 = max(int(cols[0]) - 4, 0), min(int(cols[-1]) + 5, w)
        box = (x0, max(y0 - 4, 0), x1, min(y1 + 4, h))
        extra.append((image.crop(box), "", 0.0, (box[1], x0)))
    return extra


# --- turning readings into medicines ------------------------------------------------------

# --- lab reports are not prescriptions ----------------------------------------------------

# Words that lab reports print and prescriptions rarely do (compared without spaces or
# punctuation, because small print is often read with the spaces lost).
LAB_REPORT_WORDS = (
    "biochemistry", "haematology", "hematology", "serology", "pathology", "pathologist",
    "microbiology", "immunology", "urinalysis", "histopathology", "endofreport",
    "referencerange", "biologicalreference", "registeredon", "collectedon", "receivedon",
    "reportedon", "sampletype", "specimen", "bloodsugar", "bloodglucose", "haemoglobin",
    "hemoglobin", "cholesterol", "triglyceride", "creatinine", "bilirubin", "platelet",
    "medicolegal", "labincharge", "dmlt",
)
_UNIT_RE = re.compile(r"\b(?:mg\s*/\s*dl|mmol\s*/\s*l|g\s*/\s*dl|iu\s*/\s*l|u\s*/\s*l|cells\s*/\s*cu)\b", re.I)
_RX_SIGNS = re.compile(r"\b(?:rx|tab|tablet|cap|capsule|syp|syrup|inj|injection|susp)\b\.?|\d\s*\+\s*\d\s*\+\s*\d", re.I)
LAB_REPORT_MIN_SCORE = 3
PRESCRIPTION_MIN_SIGNS = 2


def _lab_report_score(lines: list[str]) -> int:
    """How strongly the printed text looks like a lab test report."""
    squashed = "".join(re.sub(r"[^a-z]", "", line.lower()) for line in lines)
    score = sum(word in squashed for word in LAB_REPORT_WORDS)
    score += min(2, sum(bool(_UNIT_RE.search(line)) for line in lines))
    # The results table header: TEST / VALUE / UNIT / REFERENCE (or RESULT / RANGE).
    for line in lines:
        flat = re.sub(r"[^a-z]", "", line.lower())
        if sum(word in flat for word in ("test", "value", "result", "unit", "reference", "range")) >= 3:
            score += 2
            break
    return score


def _looks_like_lab_report(lines: list[str]) -> bool:
    signs = sum(len(_RX_SIGNS.findall(line)) for line in lines)
    return signs < PRESCRIPTION_MIN_SIGNS and _lab_report_score(lines) >= LAB_REPORT_MIN_SCORE


def _snap_handwriting(reading: handwriting.WordReading) -> str:
    """A handwritten word, replaced by the dataset name it closely matches."""
    match = reading.match
    if match is None or handwriting.normalise(match.name) in NOT_MEDICINES:
        return reading.text
    if match.similarity < MIN_SIMILARITY or (match.distance and reading.confidence < MIN_CONFIDENCE):
        return reading.text
    return match.name


def _record(hit: NameHit, info: LineInfo, source: str, confidence: float, line: str,
            single_word: bool = False, printed: str = "") -> dict | None:
    catalog = medicines.catalog()
    name_key = medicines.key(hit.name)
    # A lone word uploaded as a medicine name, or a handwritten line that is just the name
    # (a list of medicines), counts as context; print elsewhere on a page does not.
    words = len(medicines.TOKEN_RE.findall(line))
    alone = words == 1 and source == "handwriting"
    if alone and not single_word and hit.similarity < NO_CONTEXT_SIMILARITY:
        alone = False  # on a page, a lone fuzzy guess is not enough
    context = info.has_context or single_word or alone
    # A long handwritten line with no dose, form or strength is other writing (names,
    # addresses, notes or print misread as handwriting): names in it are chance matches.
    if (source == "handwriting" and not single_word and not info.has_context
            and words > PAGE_LINE_MAX_WORDS_WITHOUT_CONTEXT):
        return None
    if name_key in medicines.STOPWORDS and not context:
        return None
    if name_key in NOT_MEDICINES:
        return None
    # Very short names ("AZ", "Ace", "Fexo") are easy to hit by accident.
    if len(name_key) <= 4 and (hit.similarity < 1 or confidence < SHORT_NAME_CONFIDENCE or not context):
        return None
    if not context and hit.similarity < NO_CONTEXT_SIMILARITY:
        # Two independent readings can support a longer name even when the
        # dose is illegible. Compare the actual OCR words before catalog correction.
        raw = medicines.key(hit.read_as)
        if (len(raw) < 5 or confidence < WORD_MIN_CONFIDENCE_WITH_TEXT
                or not any(handwriting.edit_distance(raw, medicines.key(word)) <= 1
                           for word in medicines.TOKEN_RE.findall(printed))):
            return None
    product, products = (catalog.choose_product(hit.name, info, hit.extra.get("after", ""))
                         if hit.kind == "brand" else (None, []))
    generic = None
    if product:
        generic = catalog.generic(product["generic_id"])
    elif products:
        generic = catalog.generic(products[0]["generic_id"])
    elif hit.kind == "generic":
        ids = catalog.generic_keys.get(name_key, [])
        generic = max((catalog.generics[i] for i in ids), key=lambda g: g["brands"]) if ids else None
    variants, seen = [], set()
    for item in products if not product else []:
        ident = (item["form"], item["strength"])
        if ident not in seen:
            seen.add(ident)
            variants.append(catalog.summary(item))
    return {
        "name": hit.name,
        "kind": hit.kind,
        "generic_name": (product or {}).get("generic") or (generic or {}).get("name"),
        "generic_id": (generic or {}).get("id"),
        "drug_class": (generic or {}).get("drug_class"),
        "product": catalog.summary(product) if product else None,
        "variants": variants[:12],
        "variants_total": len(variants),
        "instructions": info.as_dict(),
        "read_as": hit.read_as,
        "line": line,
        "similarity": round(hit.similarity, 2),
        "confidence": round(confidence, 2),
        "source": source,
        "in_catalog": True,
    }


def _dataset_only_record(reading: handwriting.WordReading, info: LineInfo, line: str,
                         single_word: bool = False) -> dict | None:
    """A handwriting-dataset name that isn't in the BD Medicines catalog."""
    match = reading.match
    if match is None or medicines.key(match.name) in NOT_MEDICINES or len(medicines.key(match.name)) <= 4:
        return None
    if match.similarity < MIN_SIMILARITY or (match.distance and reading.confidence < MIN_CONFIDENCE):
        return None
    if not single_word:
        if match.similarity < PAGE_DATASET_SIMILARITY:
            return None
        if not info.has_context and len(medicines.TOKEN_RE.findall(line)) > PAGE_LINE_MAX_WORDS_WITHOUT_CONTEXT:
            return None
    return {
        "name": match.name, "kind": "brand", "generic_name": match.generic, "generic_id": None,
        "drug_class": None, "product": None, "variants": [], "variants_total": 0,
        "instructions": info.as_dict(), "read_as": reading.text, "line": line,
        "similarity": round(match.similarity, 2), "confidence": round(reading.confidence, 2),
        "source": "handwriting", "in_catalog": False,
    }


def _merge_info(first: LineInfo, second: LineInfo) -> LineInfo:
    merged = LineInfo()
    for name in merged.__dict__:
        setattr(merged, name, getattr(first, name) or getattr(second, name))
    return merged


def _read_line(printed: str, printed_score: float, words: list[Image.Image], model,
               single_word: bool = False) -> tuple[list[dict], dict]:
    """Medicines on one text line and what was read there."""
    catalog = medicines.catalog()
    typed = printed_score >= PRINTED_LINE_SCORE and sum(ch.isalnum() for ch in printed) >= 3
    readings = [] if typed else model.read_words(words)
    # On a page a header or signature can resemble a brand. Matching the raw
    # words preserves their true similarity and spelling for the review screen.
    handwritten = " ".join(_snap_handwriting(r) if single_word else r.text for r in readings if r.text)
    printed_info = parse_line(printed)

    printed_found = [rec for hit in catalog.find_in_text(printed, fuzzy_similarity=PRINTED_FUZZY)
                     if (rec := _record(hit, printed_info, "printed", printed_score, printed, single_word))]
    handwritten_found: list[dict] = []
    if readings:
        info = _merge_info(printed_info, parse_line(handwritten))
        confidence = float(np.mean([r.confidence for r in readings]))
        lexicon_matches = {r.text: r.match for r in readings if r.confidence >= MIN_CONFIDENCE and r.match}
        for hit in catalog.find_in_text(handwritten, fuzzy_similarity=HANDWRITTEN_FUZZY):
            # Among equally close spellings in the catalog, prefer the name
            # supported by the handwriting lexicon. Keep the original OCR word.
            match = lexicon_matches.get(hit.read_as)
            if hit.similarity < 1 and match and match.similarity >= hit.similarity:
                preferred = catalog.exact(match.name)
                if preferred:
                    hit.name, hit.kind, hit.similarity = preferred.name, preferred.kind, match.similarity
            record = _record(hit, info, "handwriting", confidence, handwritten, single_word, printed)
            if record:
                handwritten_found.append(record)
        named = {medicines.key(rec["name"]) for rec in handwritten_found}
        for reading in readings:
            rec = _dataset_only_record(reading, info, handwritten, single_word)
            if rec and medicines.key(rec["name"]) not in named and not catalog.exact(rec["name"]):
                handwritten_found.append(rec)
    # Typed lines: trust the print. Handwritten lines: the handwriting model is the
    # better reader; the printed engine's guesses are used when it found nothing.
    found = printed_found if typed else (handwritten_found or printed_found)
    line = {
        "text": printed if typed else (handwritten or printed),
        "printed": printed or None,
        "handwriting": handwritten or None,
        "kind": "typed" if typed else "handwritten",
        "confidence": round(printed_score if typed else
                            (float(np.mean([r.confidence for r in readings])) if readings else 0.0), 2),
    }
    return found, line


def read_prescription(content: bytes, content_type: str | None) -> dict:
    if not handwriting.model_available():
        raise ServiceUnavailableError("The handwriting model is not installed. Run ml/handwriting_ocr/train.py.")
    if not medicines.available():
        raise ServiceUnavailableError("The medicine catalog is missing. Run ml/medicines/build_medicine_catalog.py.")
    image = _open(content, content_type)
    try:
        model = handwriting.recognizer()
    except ImportError as exc:
        raise ServiceUnavailableError("Prescription reading needs onnxruntime (pip install -r requirements-ocr.txt).") from exc

    lines_out: list[dict] = []
    found: dict[str, dict] = {}

    def consider(record: dict) -> None:
        name = medicines.key(record["name"])
        current = found.get(name)
        rank = (record["product"] is not None, record["similarity"], record["confidence"])
        if current is None or rank > (current["product"] is not None, current["similarity"], current["confidence"]):
            record["order"] = current["order"] if current else len(found)
            found[name] = record

    word_ocr = _word_ocr(image) if _is_single_word(image) else None
    if word_ocr is not None and not _multiple_text_rows(word_ocr[0]):
        boxes, printed, printed_score = word_ocr
        stats = _check_is_prescription(image, boxes)
        if stats["line_art"] > WORD_MAX_LINE_ART:
            raise UnprocessableError(NOT_A_PRESCRIPTION)
        reading = model.read_words([image])[0]
        text_found = stats["text_coverage"] >= MIN_TEXT_COVERAGE
        clearly_typed = text_found and printed_score >= PRINTED_LINE_SCORE
        if not clearly_typed and reading.confidence < (WORD_MIN_CONFIDENCE_WITH_TEXT if text_found else WORD_MIN_CONFIDENCE):
            raise UnprocessableError(UNREADABLE)
        records, line = _read_line(printed if text_found else "", printed_score if text_found else 0.0, [image], model,
                                   single_word=True)
        for record in records:
            consider(record)
        lines_out.append(line)
    else:
        rows = _detect_lines(image)
        if _looks_like_lab_report([printed for _, printed, _, _ in rows]):
            raise UnprocessableError(LAB_REPORT)
        for crops, printed, printed_score, _ in rows:
            words = [word for crop in crops for _, word in _split_words(crop)]
            records, line = _read_line(printed, printed_score, words, model)
            for record in records:
                consider(record)
            lines_out.append(line)

    found_list = sorted(found.values(), key=lambda m: m.pop("order"))  # in prescription order
    return {
        "medicines": found_list,
        "lines": lines_out,
        "disclaimer": DISCLAIMER,
    }
