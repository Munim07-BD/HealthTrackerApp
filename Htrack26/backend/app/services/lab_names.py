"""Standard test names: many spellings map to one name, so trends line up.

"Hb", "Haemoglobin" and "Hemoglobin (Hb)" are all saved as "Hemoglobin", and
the name printed on the report is kept separately (``reported_name``).

The specialty for each test is a DRAFT for a medical advisor to review. The
names match the doctor specialties in ``app.models.doctor.SPECIALTIES`` so a
suggestion can be used to find a doctor directly.
"""

import difflib
import re

GENERAL = "General medicine"

# canonical name -> suggested specialty
CATALOG: dict[str, str] = {
    "Hemoglobin": "Haematology",
    "White blood cells": "Haematology",
    "Red blood cells": "Haematology",
    "Platelets": "Haematology",
    "Hematocrit": "Haematology",
    "Ferritin": "Haematology",
    "ESR": "Haematology",
    "Neutrophils": "Haematology",
    "Lymphocytes": "Haematology",
    "Monocytes": "Haematology",
    "Eosinophils": "Haematology",
    "Basophils": "Haematology",
    "MCV": "Haematology",
    "MCH": "Haematology",
    "MCHC": "Haematology",
    "RDW": "Haematology",
    "Vitamin B12": "Haematology",
    "Glucose": "Endocrinology",
    "Glucose (fasting)": "Endocrinology",
    "Glucose (random)": "Endocrinology",
    "Glucose (2h after meal)": "Endocrinology",
    "HbA1c": "Endocrinology",
    "TSH": "Endocrinology",
    "Free T4": "Endocrinology",
    "Free T3": "Endocrinology",
    "Vitamin D": "Endocrinology",
    "Calcium": "Endocrinology",
    "Total cholesterol": "Cardiology",
    "LDL cholesterol": "Cardiology",
    "HDL cholesterol": "Cardiology",
    "Triglycerides": "Cardiology",
    "Creatinine": "Nephrology",
    "Urea": "Nephrology",
    "BUN": "Nephrology",
    "Uric acid": "Nephrology",
    "eGFR": "Nephrology",
    "Sodium": "Nephrology",
    "Potassium": "Nephrology",
    "ALT": "Gastroenterology",
    "AST": "Gastroenterology",
    "Alkaline phosphatase": "Gastroenterology",
    "Total bilirubin": "Gastroenterology",
    "CRP": GENERAL,
}

# canonical name -> other spellings seen on lab reports
_SPELLINGS: dict[str, tuple[str, ...]] = {
    "Hemoglobin": ("Haemoglobin", "Hb", "Hgb", "Hemoglobin (Hb)", "Haemoglobin (Hb)"),
    "White blood cells": (
        "WBC", "White cell count", "White blood cell count", "Leukocytes", "Leucocytes",
        "Total leucocyte count", "Total leukocyte count", "TLC", "WBC count", "Total WBC count",
    ),
    "Red blood cells": (
        "RBC", "Red cell count", "Red blood cell count", "Erythrocytes", "RBC count", "Total RBC count",
    ),
    "Platelets": ("PLT", "Platelet count", "Thrombocytes", "Platelet"),
    "Hematocrit": ("Haematocrit", "HCT", "PCV", "Packed cell volume"),
    "Ferritin": ("Serum ferritin",),
    "ESR": ("Erythrocyte sedimentation rate", "ESR (Westergren)", "ESR Westergren method"),
    "Neutrophils": ("Neutrophil", "Polymorphs", "Neutrophils (polymorphs)", "Segmented neutrophils"),
    "Lymphocytes": ("Lymphocyte",),
    "Monocytes": ("Monocyte",),
    "Eosinophils": ("Eosinophil",),
    "Basophils": ("Basophil",),
    "MCV": ("Mean corpuscular volume", "Mean cell volume"),
    "MCH": ("Mean corpuscular hemoglobin", "Mean corpuscular haemoglobin", "Mean cell haemoglobin"),
    "MCHC": ("Mean corpuscular hemoglobin concentration", "Mean corpuscular haemoglobin concentration"),
    "RDW": ("RDW-CV", "Red cell distribution width", "RDW CV"),
    "Vitamin B12": ("B12", "Cobalamin", "Vitamin B-12", "Serum B12", "Serum vitamin B12"),
    "Glucose": ("Blood glucose", "Blood sugar", "Plasma glucose", "Serum glucose"),
    "Glucose (fasting)": (
        "Fasting glucose", "Fasting blood sugar", "FBS", "FBG", "Fasting blood glucose",
        "Blood glucose (fasting)", "Glucose (F)", "Plasma glucose (fasting)", "Fasting plasma glucose",
    ),
    "Glucose (random)": (
        "Random glucose", "Random blood sugar", "RBS", "Random blood glucose", "Glucose (R)",
    ),
    "Glucose (2h after meal)": (
        "Blood sugar 2 hrs ABF", "Blood sugar 2 hours after breakfast", "2 hrs ABF", "2HABF", "2 hours ABF",
        "Blood sugar 2 hrs after breakfast", "Blood glucose 2 hrs ABF", "Post prandial blood sugar",
        "Postprandial blood sugar", "PPBS", "Post prandial glucose", "2 hrs after glucose",
        "Blood sugar 2 hrs after 75gm glucose", "Plasma glucose 2 hrs ABF",
    ),
    "HbA1c": (
        "A1c", "Hemoglobin A1c", "Haemoglobin A1c", "Glycated hemoglobin", "Glycosylated hemoglobin",
        "Glycated haemoglobin", "Glycosylated haemoglobin", "HbA1C (glycated haemoglobin)",
    ),
    "TSH": ("Thyroid stimulating hormone", "Thyrotropin", "TSH (ultrasensitive)", "Serum TSH"),
    "Free T4": ("FT4", "Free thyroxine", "T4 free", "Thyroxine (free)"),
    "Free T3": ("FT3", "Free triiodothyronine", "T3 free", "Triiodothyronine (free)"),
    "Vitamin D": (
        "25-OH Vitamin D", "Vitamin D (25-OH)", "25 hydroxy vitamin D", "Vitamin D total",
        "25-Hydroxyvitamin D", "Vitamin D3",
    ),
    "Calcium": ("Serum calcium", "Ca", "Calcium total", "Total calcium"),
    "Total cholesterol": (
        "Cholesterol", "Cholesterol total", "Serum cholesterol", "Total cholesterol (TC)",
        "T. Cholesterol", "TC",
    ),
    "LDL cholesterol": (
        "LDL", "LDL-C", "Low density lipoprotein", "LDL cholesterol (calculated)", "LDL (direct)",
        "LDL cholesterol direct",
    ),
    "HDL cholesterol": ("HDL", "HDL-C", "High density lipoprotein"),
    "Triglycerides": ("TG", "Triglyceride", "Serum triglycerides", "TGL", "Serum triglyceride"),
    "Creatinine": ("Serum creatinine", "Creatinine (serum)", "S. creatinine", "S creatinine"),
    "Urea": ("Blood urea", "Serum urea"),
    "BUN": ("Blood urea nitrogen", "Urea nitrogen"),
    "Uric acid": ("Serum uric acid", "Uric acid (serum)", "S. uric acid"),
    "eGFR": ("Estimated GFR", "GFR (estimated)", "Glomerular filtration rate"),
    "Sodium": ("Na", "Serum sodium", "Sodium (Na)", "Na+"),
    "Potassium": ("K", "Serum potassium", "Potassium (K)", "K+"),
    "ALT": ("SGPT", "Alanine aminotransferase", "ALT (SGPT)", "Alanine transaminase", "SGPT (ALT)"),
    "AST": ("SGOT", "Aspartate aminotransferase", "AST (SGOT)", "Aspartate transaminase", "SGOT (AST)"),
    "Alkaline phosphatase": ("ALP", "Alk phos", "Alkaline phosphatase (ALP)", "Serum alkaline phosphatase"),
    "Total bilirubin": ("Bilirubin total", "T. bilirubin", "Serum bilirubin (total)", "Bilirubin (total)"),
    "CRP": ("C-reactive protein", "hs-CRP", "CRP (high sensitivity)", "C reactive protein"),
}


def name_key(name: str | None) -> str:
    """Lower case, with every run of punctuation and spaces turned into one space."""
    return re.sub(r"[^a-z0-9+]+", " ", (name or "").lower()).strip()


_SYNONYMS: dict[str, str] = {}
for _canonical, _others in _SPELLINGS.items():
    for _spelling in (_canonical, *_others):
        _SYNONYMS.setdefault(name_key(_spelling), _canonical)
for _canonical in CATALOG:
    _SYNONYMS.setdefault(name_key(_canonical), _canonical)


# OCR misreads these characters in test names ("HbAlc", "Hb A1C", "GIucose"), and
# drops spaces between words ("TotalWBCCount"). Both sides are folded the same way.
_OCR_FOLD = str.maketrans({"l": "1", "i": "1", "|": "1", "o": "0"})


def _folded(key: str) -> str:
    return key.replace(" ", "").translate(_OCR_FOLD)


_FOLDED: dict[str, str] = {}
for _key, _canonical in _SYNONYMS.items():
    _FOLDED.setdefault(_folded(_key), _canonical)


_COMPACT: dict[str, str] = {}
for _key, _canonical in _SYNONYMS.items():
    _COMPACT.setdefault(_key.replace(" ", ""), _canonical)


def _close_spelling(attempt: str) -> str | None:
    """A known test one or two OCR slips away ("Neurophils", "Haemog'obin").

    Kept strict, because a wrong match is worse than none: the name must be long, start
    with the same three letters (so HDL, LDL and VLDL never meet), match closely, and
    point clearly to one test.
    """
    compact = attempt.replace(" ", "")
    if len(compact) < 8:
        return None
    scored = sorted(
        ((difflib.SequenceMatcher(None, compact, known).ratio(), known)
         for known in _COMPACT if known[:3] == compact[:3] and abs(len(known) - len(compact)) <= 2),
        reverse=True,
    )
    if not scored or scored[0][0] < 0.88:
        return None
    best = _COMPACT[scored[0][1]]
    if any(ratio > scored[0][0] - 0.05 and _COMPACT[known] != best for ratio, known in scored[1:]):
        return None
    return best


def _lookup(name: str) -> str | None:
    """The canonical test for a printed name, trying the forms labs and OCR produce."""
    key = name_key(name)
    if not key:
        return None
    tries = [key]
    # "S. Uric Acid", "S Creatinine": S. stands for serum.
    if key.startswith("s "):
        tries += ["serum " + key[2:], key[2:]]
    # "ESR (Westergren)", "HCT (PCV)", "Fasting Blood Sugar (FBS)": the name, then the bracket.
    outside = name_key(re.sub(r"\(.*?\)|\[.*?\]", " ", name))
    inside = [name_key(part) for part in re.findall(r"\((.*?)\)", name)]
    tries += [outside, *inside]
    # Dotted abbreviations: "R.B.S.", "S.G.P.T." read as single letters.
    tries += [attempt.replace(" ", "") for attempt in list(tries)
              if len(attempt.split()) > 1 and all(len(part) == 1 for part in attempt.split())]
    for attempt in tries:
        if attempt in _SYNONYMS:
            return _SYNONYMS[attempt]
    for attempt in tries:
        # Only for names long enough that folding cannot make two tests collide.
        if len(attempt.replace(" ", "")) >= 4 and _folded(attempt) in _FOLDED:
            return _FOLDED[_folded(attempt)]
    for attempt in tries:
        close = _close_spelling(attempt)
        if close:
            return close
    return None


def canonical_name(name: str) -> str:
    """The standard name for a known test, otherwise the name as given (trimmed)."""
    cleaned = " ".join(name.split())
    return _lookup(cleaned) or cleaned


def is_known(name: str) -> bool:
    return _lookup(name) is not None


def catalog_specialty(name: str) -> str | None:
    """The suggested specialty for a known test, or None when the test is not in the catalog."""
    canonical = _lookup(name)
    return CATALOG.get(canonical) if canonical else None
