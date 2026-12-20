import math
import re
import shutil
import statistics
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

import pdfplumber
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import ServiceUnavailableError, UnprocessableError
from app.services.lab_names import GENERAL, canonical_name, catalog_specialty, is_known

MAX_TEXT_PAGES = 50
MAX_OCR_PAGES = 5
# Photos with a longer side below this are enlarged before OCR (at most MAX_UPSCALE times).
MIN_OCR_SIDE = 2000
MAX_UPSCALE = 3.0


def specialty_for(test_name: str) -> str:
    return catalog_specialty(test_name) or GENERAL


# --- lab table rows -------------------------------------------------------------------
# A row is "<test name> <result> [H/L flag] <unit> [<reference>]", in that order, as
# Bangladeshi and most other lab reports print it. The reader is cautious: a row it
# cannot understand is skipped, and the patient checks every value before saving.

# A number as labs print it: 7.4, 05, 11,200 or (lakh style) 2,45,000.
_NUM = r"\d+(?:[.,]\d+)*"
# A flag can touch the number ("10.8L", "32H").
_VALUE = re.compile(rf"(?<![\w.,/-])({_NUM})(?:(H|L)(?=\s|$))?(?![\w/%])")
_FLAG = re.compile(r"^\s*(?:\(?\s*(?:H|L|HH|LL|High|Low|HIGH|LOW|\*+|↑|↓)\s*\)?)(?=\s|$)")

# Units made of several words come first, so they are taken whole.
_MULTI_WORD_UNITS = [
    r"mm\s*in\s*(?:the\s*)?1\s*st\s*h(?:ou)?r", r"mm\s*/\s*1\s*st\s*h(?:ou)?r", r"mm\s*in\s*1\s*h(?:ou)?r",
    r"[x×]\s*10\s*\^?\s*[0-9³⁹¹²]+\s*/\s*[µμu]?[lL]", r"10\s*\^\s*[0-9]+\s*/\s*[µμu]?[lL]",
    r"million\s*/\s*c(?:u)?mm", r"lakh\s*/\s*c(?:u)?mm",
]
_MULTI_UNIT = re.compile(r"^\s*(" + "|".join(_MULTI_WORD_UNITS) + r")(?=\s|$|[(\[])", re.I)
_KNOWN_UNITS = {
    "%", "g/dl", "mg/dl", "mmol/l", "iu/l", "u/l", "fl", "pg", "ng/ml", "ng/dl", "pg/ml", "meq/l",
    "miu/l", "miu/ml", "uiu/ml", "µiu/ml", "μiu/ml", "mm/hr", "µmol/l", "umol/l", "μmol/l", "g/l",
    "mg/l", "/cumm", "/cmm", "/µl", "/ul", "/mm3", "cells/cumm", "sec", "secs", "seconds", "ratio",
    "gm/dl", "mg%", "iu/ml", "u/ml", "nmol/l", "pmol/l", "µg/dl", "ug/dl", "mcg/dl", "ml/min",
    "ml/min/1.73m2", "fl.", "pg.", "mg/24h", "g/24h",
}
_UNIT_TOKEN = re.compile(r"^\s*([^\s]+)")
_GARBLED_UNIT = re.compile(r"^\s*[^\s]{1,8}/[^\s]{1,6}(?=\s)")

_RANGE = re.compile(rf"^\s*[(\[]?\s*({_NUM})\s*(?:-|–|—|to)\s*({_NUM})\s*[)\]]?")
_UP_TO = re.compile(rf"^\s*[(\[]?\s*(?:<=?|≤|up\s*to|upto|less\s+than|below)\s*({_NUM})", re.I)
_AT_LEAST = re.compile(rf"^\s*[(\[]?\s*(?:>=?|≥|more\s+than|above|greater\s+than)\s*({_NUM})", re.I)

# Words that mark a heading or patient detail, not a test ("Age : 45 Years").
_NOT_TESTS = {
    "age", "date", "phone", "mobile", "page", "bill", "invoice", "time", "road", "house", "id",
    "reg", "registration", "serial", "sl", "no", "ref", "referred", "dr", "specimen", "sample",
    "collected", "received", "reported", "printed", "delivery", "room", "bed", "ward", "cabin",
    "years", "yrs", "y", "sex", "contact", "tel", "fax", "email", "hotline", "lab",
}
_COUNT_UNITS = re.compile(r"cumm|cmm|[µμu]l\b|mm3", re.I)


def _number(text: str, unit: str = "") -> float | None:
    """Read a printed number. Commas group thousands ("11,200", "2,45,000"); a lone
    comma before one or two digits is a decimal comma ("2,5"). OCR sometimes turns
    the thousands comma into a dot ("11.200"), which only makes sense for counts."""
    text = text.strip()
    groups = re.split(r"[.,]", text)
    separators = re.findall(r"[.,]", text)
    try:
        if not separators:
            return float(text)
        if len(separators) > 1:
            if all(len(g) in (2, 3) for g in groups[1:]) and len(groups[-1]) == 3:
                return float("".join(groups))
            return None
        whole, part = groups
        if separators[0] == "," and len(part) == 3:
            return float(whole + part)
        if separators[0] == "." and len(part) == 3 and _COUNT_UNITS.search(unit):
            return float(whole + part)
        return float(f"{whole}.{part}")
    except ValueError:
        return None


def _clean_line(text: str) -> str:
    text = text.replace("|", " ").replace("\t", " ")
    text = re.sub(r"(?<=[A-Za-z])0(?=[A-Za-z])", "o", text)  # OCR: "Gluc0se"
    return " ".join(text.split())


def _name_ok(name: str) -> bool:
    letters = sum(ch.isalpha() for ch in name)
    if letters < 2 or not name[:1].isalpha() or len(name) > 45 or len(name.split()) > 7:
        return False
    words = set(re.sub(r"[^a-z0-9]+", " ", name.lower()).split())
    return not (words & _NOT_TESTS)


def _take_unit(rest: str) -> tuple[str | None, str]:
    multi = _MULTI_UNIT.match(rest)
    if multi:
        return " ".join(multi.group(1).split()), rest[multi.end():]
    token = _UNIT_TOKEN.match(rest)
    if not token:
        return None, rest
    word = token.group(1).rstrip(",;")
    lowered = word.lower()
    if not any(ch.isalpha() for ch in word) and word != "%":
        return None, rest
    if lowered in _KNOWN_UNITS or ("/" in word and re.search(r"[a-zA-Zµμ%]", word.split("/")[-1] or "")):
        return word, rest[token.end():]
    return None, rest


def _take_reference(rest: str, unit: str) -> tuple[float | None, float | None, str]:
    rest = re.sub(r"^\s*(?:ref(?:erence)?\.?\s*(?:range|value|interval)?\s*[:=-]?)", "", rest, flags=re.I)
    match = _RANGE.match(rest)
    if match:
        low, high = _number(match.group(1), unit), _number(match.group(2), unit)
        if low is not None and high is not None and low <= high:
            return low, high, rest[match.end():]
        return None, None, rest
    match = _UP_TO.match(rest)
    if match:
        return None, _number(match.group(1), unit), rest[match.end():]
    match = _AT_LEAST.match(rest)
    if match:
        return _number(match.group(1), unit), None, rest[match.end():]
    return None, None, rest


def parse_row(text: str) -> dict | None:
    """One lab value from a table row, or None when the row does not look like one."""
    line = _clean_line(text)
    for match in _VALUE.finditer(line):
        name = line[:match.start()].strip(" :=-.").strip()
        if not _name_ok(name):
            continue
        rest = line[match.end():]
        flag = _FLAG.match(rest)
        if flag:
            rest = rest[flag.end():]
        unit, after_unit = _take_unit(rest)
        if unit:
            low, high, _ = _take_reference(after_unit, unit)
        elif is_known(name) and _GARBLED_UNIT.match(rest) and _RANGE.match(rest[_GARBLED_UNIT.match(rest).end():]):
            # OCR mangled the unit ("g/dL" read as "7P/6"): keep the value and range, and
            # leave the unit empty for the patient to fill in rather than guessing it.
            low, high, _ = _take_reference(rest[_GARBLED_UNIT.match(rest).end():], "")
        else:
            # Some reports print the reference before the unit.
            low, high, after_reference = _take_reference(rest, "")
            if low is None and high is None:
                continue  # a number inside the name ("2 hrs"), or not a row at all
            unit, _ = _take_unit(after_reference)
            if unit:
                low, high, _ = _take_reference(rest, unit)
        value = _number(match.group(1), unit or "")
        if value is None:
            continue
        candidate = dict(test_name=canonical_name(name), reported_name=name, value=value, unit=unit or "")
        if low is not None:
            candidate["reference_low"] = low
        if high is not None:
            candidate["reference_high"] = high
        if not unit and not is_known(name):
            return None  # a range with no unit is only trusted for tests we know
        return candidate
    return None


def _parse(text: str, page: int) -> list[dict]:
    candidates = []
    for line in text.splitlines():
        row = parse_row(line)
        if row is not None:
            candidates.append({**row, "source": " ".join(line.split()), "page": page})
    return candidates


def _run(command: list[str], image: bytes | None = None) -> bytes:
    try:
        return subprocess.run(
            command, input=image, capture_output=True, check=True, timeout=12,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise UnprocessableError("Unable to read this report. Try a clearer image or enter the values manually.") from exc


# --- OCR engines ----------------------------------------------------------------
# Tesseract (installed in the Docker image) is used when present. Otherwise the
# offline RapidOCR engine is used if installed (pip install -r requirements-ocr.txt),
# so photos can be read on a machine without Tesseract and without internet.

_rapid_engine = None


def _rapid_ocr():
    global _rapid_engine
    if _rapid_engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Reading photos needs the offline OCR engine, which is not installed on the server "
                "(pip install -r requirements-ocr.txt)."
            ) from exc
        _rapid_engine = RapidOCR()
    return _rapid_engine


def _rows_from_boxes(boxes: list) -> str:
    """Join RapidOCR's word boxes into text lines, left to right, top to bottom.

    Phone photos are rarely straight, so the words are first turned by the page's tilt
    (the median slope of the long boxes); then a word starts a new line when it sits
    more than half a line below the line before it.
    """
    items, angles, heights = [], [], []
    for box, text, _score in boxes:
        (x0, y0), (x1, y1), _, (x3, y3) = box[:4]
        width, height = math.hypot(x1 - x0, y1 - y0), math.hypot(x3 - x0, y3 - y0)
        if height > 0 and width > 2 * height:
            angles.append(math.atan2(y1 - y0, x1 - x0))
        heights.append(height)
        items.append((x0, (y0 + y1 + box[2][1] + y3) / 4, text))
    if not items:
        return ""
    angle = statistics.median(angles) if angles else 0.0
    cos, sin = math.cos(-angle), math.sin(-angle)
    turned = sorted(((x * sin + y * cos), (x * cos - y * sin), text) for x, y, text in items)
    gap = max(statistics.median(heights) * 0.55, 1.0)
    rows: list[list[tuple]] = []
    for item in turned:
        if rows and item[0] - statistics.fmean(i[0] for i in rows[-1]) <= gap:
            rows[-1].append(item)
        else:
            rows.append([item])
    return "\n".join(" ".join(i[2] for i in sorted(row, key=lambda i: i[1])) for row in rows)


def _prepare_photo(image: bytes) -> bytes:
    """Upright, grey, enlarged when small: small text is what OCR misreads most."""
    try:
        picture = ImageOps.exif_transpose(Image.open(BytesIO(image)))
    except (UnidentifiedImageError, OSError) as exc:
        raise UnprocessableError("This file is not a readable image. Upload a JPG or PNG photo, or a PDF.") from exc
    picture = picture.convert("L")
    longest = max(picture.size)
    if longest < MIN_OCR_SIDE:
        scale = min(MAX_UPSCALE, MIN_OCR_SIDE / longest)
        picture = picture.resize((round(picture.width * scale), round(picture.height * scale)), Image.LANCZOS)
    picture = ImageOps.autocontrast(picture, cutoff=1)
    buffer = BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


# --- reading a picture with both engines ------------------------------------------------
# RapidOCR reads values most reliably, so its reading leads. Tesseract, when installed,
# reads the same picture as a second opinion: it fills in units or ranges RapidOCR could
# not read, and every value the two engines read differently is marked for the patient
# to check against the paper report.


def _rapid_text(prepared: bytes) -> str:
    try:
        boxes, _ = _rapid_ocr()(prepared)
    except ServiceUnavailableError:
        raise
    except Exception as exc:
        raise UnprocessableError("Unable to read this report. Try a clearer image or enter the values manually.") from exc
    return _rows_from_boxes(boxes or [])


def _tesseract_text(prepared: bytes) -> str:
    return _run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"], prepared).decode("utf-8", errors="replace")


def _rapid_installed() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def _engines() -> list:
    engines = []
    if _rapid_installed():
        engines.append(_rapid_text)
    if shutil.which("tesseract"):
        engines.append(_tesseract_text)
    # With neither installed, RapidOCR's error explains what to install.
    return engines or [_rapid_text]


def _show(value: float) -> str:
    return f"{value:g}"


def _merge(readings: list[list[dict]]) -> list[dict]:
    """One list of candidates from every engine's reading, led by the first engine."""
    if len(readings) == 1:
        return readings[0]
    lead, *others = readings
    taken = [set() for _ in others]
    merged = []
    for found in lead:
        candidate = dict(found)
        for index, other in enumerate(others):
            match = next((j for j, o in enumerate(other)
                          if j not in taken[index] and o["test_name"].casefold() == candidate["test_name"].casefold()), None)
            if match is None:
                continue
            taken[index].add(match)
            second = other[match]
            if abs(second["value"] - candidate["value"]) > 1e-9:
                candidate["check"] = (
                    f"Read as {_show(candidate['value'])} by one reader and {_show(second['value'])} by the other. "
                    "Check this value on the report."
                )
            if not candidate["unit"] and second["unit"]:
                candidate["unit"] = second["unit"]
            ours = (candidate.get("reference_low"), candidate.get("reference_high"))
            theirs = (second.get("reference_low"), second.get("reference_high"))
            if ours == (None, None) and theirs != (None, None):
                candidate.update({k: v for k, v in zip(("reference_low", "reference_high"), theirs) if v is not None})
            elif theirs != (None, None) and ours != theirs and "check" not in candidate:
                candidate["check"] = "The reference range was read in two different ways. Check it on the report."
        merged.append(candidate)
    for index, other in enumerate(others):
        for j, found in enumerate(other):
            if j not in taken[index]:
                merged.append({**found, "check": "Only one of the two readers found this row. Check it on the report."})
    return merged


def _read_picture(image: bytes, page: int) -> list[dict]:
    prepared = _prepare_photo(image)
    readings, failure = [], None
    for engine in _engines():
        try:
            readings.append(_parse(engine(prepared), page))
        except (UnprocessableError, ServiceUnavailableError) as exc:
            failure = failure or exc
    if not readings:
        raise failure
    return _merge(readings)


SMALL_PHOTO_SIDE = 1000


def reading_notice(content: bytes, *, is_pdf: bool, candidates: list[dict]) -> str | None:
    """A hint for the patient when a reading is likely to be incomplete."""
    if not is_pdf:
        try:
            size = max(Image.open(BytesIO(content)).size)
        except (UnidentifiedImageError, OSError):
            size = None
        if size is not None and size < SMALL_PHOTO_SIDE:
            return ("This photo is small, so some values may have been missed or misread. "
                    "A closer, sharper photo of the report, or the PDF from the lab, reads much better.")
    if not candidates:
        return ("No test values were found. If this is a lab report, try a straight, well-lit photo "
                "or the PDF from the lab, or add the values by hand.")
    return None


def _page_image(content: bytes, page: pdfplumber.page.Page) -> bytes:
    """Render one scanned PDF page to PNG: Poppler when installed, else pdfplumber's renderer."""
    if shutil.which("pdftoppm"):
        # The decrypted PDF exists on disk only for this call, in a private temp folder.
        with tempfile.TemporaryDirectory(prefix="htrack26-") as folder:
            source = Path(folder) / "report.pdf"
            source.write_bytes(content)
            return _run([
                "pdftoppm", "-f", str(page.page_number), "-l", str(page.page_number),
                "-singlefile", "-scale-to", "2200", "-png", str(source),
            ])
    buffer = BytesIO()
    page.to_image(resolution=200).original.save(buffer, format="PNG")
    return buffer.getvalue()


def extract_candidates(content: bytes, *, is_pdf: bool = True) -> list[dict]:
    """Test values found in a report's (decrypted) bytes, for the patient to confirm."""
    if not is_pdf:
        return _read_picture(content, 1)

    candidates = []
    with pdfplumber.open(BytesIO(content)) as pdf:
        scanned_pages = []
        for page in pdf.pages[:MAX_TEXT_PAGES]:
            parsed = _parse(page.extract_text() or "", page.page_number)
            candidates.extend(parsed)
            if not parsed and page.images:
                scanned_pages.append(page)
        for page in scanned_pages[:MAX_OCR_PAGES]:
            candidates.extend(_read_picture(_page_image(content, page), page.page_number))
    return sorted(candidates, key=lambda candidate: candidate["page"])
