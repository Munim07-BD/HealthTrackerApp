import re

PATTERNS = {
    "Hemoglobin": r"(?:ha?emoglobin|hgb|hb)",
    "Glucose": r"(?:fasting blood glucose|fasting glucose|glucose)",
    "Creatinine": r"(?:serum creatinine|creatinine)",
    "HbA1c": r"(?:hba1c|hemoglobin a1c)",
    "Total cholesterol": r"(?:total cholesterol|cholesterol total)",
}

def extract_candidates(path):
    import pdfplumber
    candidates = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages[:50]:
            for line in (page.extract_text() or "").splitlines():
                for name, pattern in PATTERNS.items():
                    match = re.match(r"^\s*" + pattern + r"\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(mg/d[lL]|g/d[lL]|mmol/[lL]|%)", line, re.I)
                    if match:
                        candidates.append({"test_name": name, "value": float(match[1]), "unit": match[2], "source": line, "page": page.page_number})
    return candidates
