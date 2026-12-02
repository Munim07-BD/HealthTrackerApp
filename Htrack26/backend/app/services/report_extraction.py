import re
import subprocess
from pathlib import Path

import pdfplumber

from app.core.exceptions import ServiceUnavailableError, UnprocessableError

TESTS = {
    "Hemoglobin": (r"(?:ha?emoglobin|hgb|hb)", "Haematology"),
    "Glucose": (r"(?:fasting blood glucose|fasting glucose|glucose)", "Endocrinology"),
    "Creatinine": (r"(?:serum creatinine|creatinine)", "Nephrology"),
    "HbA1c": (r"(?:hba1c|hemoglobin a1c)", "Endocrinology"),
    "Total cholesterol": (r"(?:total cholesterol|cholesterol total)", "Cardiology"),
}
NUMBER = r"-?\d+(?:\.\d+)?"
UNIT = r"(?:mg/dl|g/dl|mmol/l|[µμu]mol/l|%)"
REFERENCE = re.compile(rf"^\s*(?:\(|\[)?\s*({NUMBER})\s*[-–—]\s*({NUMBER})")
MAX_TEXT_PAGES = 50
MAX_OCR_PAGES = 5


def specialty_for(test_name: str) -> str:
    for name, (alias, specialty) in TESTS.items():
        if test_name.casefold() == name.casefold() or re.fullmatch(alias, test_name, re.I):
            return specialty
    return "General medicine"


def _parse(text: str, page: int) -> list[dict]:
    candidates = []
    for line in text.splitlines():
        for name, (alias, _) in TESTS.items():
            match = re.match(rf"^\s*{alias}\s*[:=]?\s*({NUMBER})\s*({UNIT})", line, re.I)
            if match:
                value, unit = match.groups()
                candidate = dict(test_name=name, value=float(value), unit=unit, source=line, page=page)
                reference = REFERENCE.match(line[match.end():])
                if reference:
                    lower, upper = map(float, reference.groups())
                    if lower <= upper:
                        candidate.update(reference_low=lower, reference_high=upper)
                candidates.append(candidate)
                break
    return candidates


def _run(command: list[str], image: bytes | None = None) -> bytes:
    try:
        return subprocess.run(
            command, input=image, capture_output=True, check=True, timeout=12,
        ).stdout
    except FileNotFoundError as exc:
        raise ServiceUnavailableError("Report OCR requires Tesseract and Poppler on the backend.") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise UnprocessableError("Unable to read this report. Try a clearer image or enter the values manually.") from exc


def _ocr(image: Path | bytes) -> str:
    return _run(
        ["tesseract", str(image) if isinstance(image, Path) else "stdin", "stdout", "-l", "eng", "--psm", "6"],
        image if isinstance(image, bytes) else None,
    ).decode("utf-8", errors="replace")


def extract_candidates(path: Path, *, is_pdf: bool = True) -> list[dict]:
    if not is_pdf:
        return _parse(_ocr(path), 1)

    candidates = []
    scanned_pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages[:MAX_TEXT_PAGES]:
            parsed = _parse(page.extract_text() or "", page.page_number)
            candidates.extend(parsed)
            if not parsed and page.images:
                scanned_pages.append(page.page_number)
    for page in scanned_pages[:MAX_OCR_PAGES]:
        image = _run([
            "pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-scale-to", "2200", "-png", str(path),
        ])
        candidates.extend(_parse(_ocr(image), page))
    return sorted(candidates, key=lambda candidate: candidate["page"])
