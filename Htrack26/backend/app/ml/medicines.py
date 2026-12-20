"""Offline Bangladesh medicine catalog (BD Medicines dataset) and prescription-line parsing.

* Every brand product (21k) with generic, strength, dosage form, manufacturer and price.
* Every generic (1.7k) with drug class and monograph sections (indications, dosage,
  side effects, contraindications, pregnancy, ...).
* Finds medicine names - brand or generic, one to three words - in a line of
  prescription text, typed or read from handwriting, and parses the dosage form,
  strength, dose pattern (1+0+1), frequency, meal timing and duration around them.

Built by ml/medicines/build_medicine_catalog.py from the "BD Medicines" CSV folder.
"""

from __future__ import annotations

import gzip
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.ml.handwriting import edit_distance

DATA_PATH = Path(__file__).resolve().parent / "data" / "bd_medicines.json.gz"

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Prescription shorthand -> dosage form, and which catalog forms belong to it.
FORM_ALIASES = {
    "tab": "Tablet", "tabs": "Tablet", "tablet": "Tablet", "tablets": "Tablet",
    "cap": "Capsule", "caps": "Capsule", "capsule": "Capsule", "capsules": "Capsule",
    "syp": "Syrup", "syr": "Syrup", "syrup": "Syrup",
    "susp": "Suspension", "suspension": "Suspension",
    "inj": "Injection", "injection": "Injection", "infusion": "Injection",
    "drop": "Drops", "drops": "Drops", "gtt": "Drops", "e/d": "Drops",
    "cream": "Cream", "crm": "Cream", "oint": "Ointment", "ointment": "Ointment",
    "gel": "Gel", "lotion": "Lotion", "spray": "Spray", "shampoo": "Shampoo",
    "inh": "Inhaler", "inhaler": "Inhaler", "rotacap": "Inhaler", "nebuliser": "Inhaler",
    "supp": "Suppository", "suppository": "Suppository",
    "sachet": "Powder", "powder": "Powder", "pwd": "Powder", "sol": "Solution", "solution": "Solution",
}
FORM_MATCHES = {
    "Tablet": ("tablet",), "Capsule": ("capsule",), "Syrup": ("syrup", "elixir"),
    "Suspension": ("suspension",), "Injection": ("injection", "infusion"), "Drops": ("drop", "ophthalmic", "otic", "nasal"),
    "Cream": ("cream",), "Ointment": ("ointment",), "Gel": ("gel",), "Lotion": ("lotion",), "Spray": ("spray",),
    "Shampoo": ("shampoo",), "Inhaler": ("inhaler", "inhalation"), "Suppository": ("suppositor",),
    "Powder": ("powder", "sachet", "granule"), "Solution": ("solution",),
}
FREQUENCY = {
    "od": "once daily", "qd": "once daily", "bd": "twice daily", "bid": "twice daily",
    "tds": "three times daily", "tid": "three times daily", "qid": "four times daily", "qds": "four times daily",
    "hs": "at bedtime", "sos": "when needed", "prn": "when needed", "stat": "immediately",
}
# Ordinary words on prescription pads that are also brand names somewhere in the catalog.
STOPWORDS = {
    "care", "bone", "name", "age", "sex", "date", "address", "phone", "mobile", "clinic", "hospital", "chamber",
    "doctor", "consultant", "medicine", "professor", "diagnosis", "advice", "follow", "visit", "next", "days",
    "month", "week", "signature", "weight", "pulse", "history", "investigation", "city", "medical", "college",
    "road", "house", "after", "before", "meal", "meals", "morning", "night", "noon", "daily", "once", "twice",
    "water", "milk", "food", "continue", "take", "apply", "eye", "ear", "nose", "skin", "pain", "fever", "cold",
    "cough", "test", "blood", "urine", "sugar", "normal", "high", "low", "plus", "forte", "total", "rest",
    "diet", "protein", "diabetic", "drink", "plenty", "glass", "salt", "oil", "exercise", "walk", "sleep",
    "mbbs", "fcps", "frcp", "mrcp", "bmdc", "reg", "patient", "dr",
}
STRENGTH_RE = re.compile(
    r"(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*)\s*(mg|mcg|µg|ug|gm|g|ml|iu|%|units?)(?![a-z])", re.I)
DOSE_PART = r"(\d(?:\.\d)?|½|1/2)"
DOSE_RE = re.compile(rf"(?<![\d.]){DOSE_PART}\s*\+\s*{DOSE_PART}\s*\+\s*{DOSE_PART}(?:\s*\+\s*{DOSE_PART})?")
# Not part of a longer number (":1050 D. Sachin" is a registration number and a name).
DURATION_RE = re.compile(r"(?<![\d.])(\d{1,3})\s*(days?|weeks?|wks?|months?|mo|din|দিন|সপ্তাহ|মাস|d(?!\.))(?![a-z])", re.I)
# Longest believable course of treatment, per unit.
MAX_DURATION = {"days": 365, "weeks": 52, "months": 24}
TIMING_PATTERNS = (
    (re.compile(r"after\s+(meal|meals|food|eating)|\bp/?c\b|খাবার\s*পরে", re.I), "after meals"),
    (re.compile(r"before\s+(meal|meals|food|eating)|\ba/?c\b|empty\s+stomach|খাবার\s*আগে", re.I), "before meals"),
    (re.compile(r"\bat\s+night\b|\bbed\s*time\b|\bh/?s\b", re.I), "at bedtime"),
)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-'][A-Za-z0-9]+)*")
_ATTACHED_AMOUNT = re.compile(r"(?<=[A-Za-z])\d+[A-Za-z]*$")


def key(text: str) -> str:
    """Spelling-insensitive key: "Napa-Extend", "NAPA extend" -> "napaextend"."""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _bigrams(text: str) -> set[str]:
    padded = f"^{text}$"
    return {padded[i:i + 2] for i in range(len(padded) - 1)}


# --- line parsing -------------------------------------------------------------------

@dataclass
class LineInfo:
    form: str | None = None
    strength: str | None = None
    strength_value: str | None = None
    dose: str | None = None
    dose_meaning: str | None = None
    frequency: str | None = None
    timing: str | None = None
    duration: str | None = None

    @property
    def has_context(self) -> bool:
        """The line looks like a prescription item (form, strength or dose given)."""
        return bool(self.form or self.strength or self.dose or self.frequency)

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v and k != "strength_value"}


def _dose_meaning(parts: list[str]) -> str:
    names = ["morning", "noon", "night"] if len(parts) == 3 else ["morning", "noon", "evening", "night"]
    said = []
    for amount, when in zip(parts, names):
        amount = "½" if amount in ("½", "1/2", "0.5") else amount
        if amount not in ("0", "0.0"):
            said.append(f"{amount} in the {when}" if when != "night" else f"{amount} at night")
    return ", ".join(said) or "none"


def parse_line(text: str) -> LineInfo:
    text = text.translate(BANGLA_DIGITS)
    info = LineInfo()
    for token in re.findall(r"[A-Za-z/]+\.?", text):
        form = FORM_ALIASES.get(token.lower().rstrip("."))
        if form:
            info.form = form
            break
    strength = STRENGTH_RE.search(text)
    if strength:
        unit = strength.group(2).lower().replace("gm", "g").replace("µg", "mcg").replace("ug", "mcg")
        info.strength = f"{strength.group(1).replace(' ', '')} {unit}"
        info.strength_value = strength.group(1).replace(" ", "")
    dose = DOSE_RE.search(text)
    if dose:
        parts = [p for p in dose.groups() if p]
        info.dose = "+".join(parts)
        info.dose_meaning = _dose_meaning(parts)
    for token in re.findall(r"[A-Za-z]+", text):
        if token.lower() in FREQUENCY:
            info.frequency = FREQUENCY[token.lower()]
            break
    for pattern, label in TIMING_PATTERNS:
        if pattern.search(text):
            info.timing = label
            break
    duration = DURATION_RE.search(text)
    if duration:
        unit = duration.group(2).lower()
        unit = {"d": "days", "din": "days", "দিন": "days", "wk": "weeks", "wks": "weeks", "mo": "months",
                "সপ্তাহ": "weeks", "মাস": "months"}.get(unit, unit)
        if not unit.endswith("s") and duration.group(1) != "1":
            unit += "s"
        if 0 < int(duration.group(1)) <= MAX_DURATION.get(unit if unit.endswith("s") else unit + "s", 365):
            info.duration = f"{duration.group(1)} {unit}"
    return info


# --- catalog --------------------------------------------------------------------------

@dataclass
class NameHit:
    kind: str            # "brand" or "generic"
    name: str            # canonical spelling
    read_as: str
    similarity: float
    tokens: tuple[int, int] = (0, 0)
    extra: dict = field(default_factory=dict)


class MedicineCatalog:
    def __init__(self, data: dict):
        self.brands: list[dict] = data["brands"]
        self.generics: dict[int, dict] = {g["id"]: g for g in data["generics"]}
        self.dosage_forms = data.get("dosage_forms", [])
        self.drug_classes = data.get("drug_classes", [])
        self.indications = data.get("indications", [])
        self.manufacturers = {m["name"]: m for m in data.get("manufacturers", [])}
        self.brand_by_id = {b["id"]: b for b in self.brands}
        self.brand_keys: dict[str, list[dict]] = defaultdict(list)
        for brand in self.brands:
            self.brand_keys[key(brand["name"])].append(brand)
        self.generic_keys: dict[str, list[int]] = defaultdict(list)
        for generic in self.generics.values():
            name = generic["name"]
            self.generic_keys[key(name)].append(generic["id"])
            head = re.split(r"\s*\+\s*|\s+", name)[0]
            if len(head) >= 5 and key(head) != key(name) and key(head) not in STOPWORDS:
                self.generic_keys[key(head)].append(generic["id"])
        self._grams: dict[str, set[str]] = defaultdict(set)
        for k in list(self.brand_keys) + list(self.generic_keys):
            if len(k) >= 4:
                for gram in _bigrams(k):
                    self._grams[gram].add(k)

    @classmethod
    def load(cls, path: Path = DATA_PATH) -> "MedicineCatalog":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return cls(json.load(handle))

    # --- names ---------------------------------------------------------------------

    def exact(self, text: str) -> NameHit | None:
        k = key(text)
        if k in self.brand_keys:
            return NameHit("brand", self._spelling(self.brand_keys[k]), text, 1.0)
        if k in self.generic_keys:
            return NameHit("generic", self._generic_for_key(k)["name"], text, 1.0)
        return None

    def fuzzy(self, text: str, min_similarity: float) -> NameHit | None:
        k = key(text)
        if len(k) < 5:
            return None
        grams = _bigrams(k)
        votes: dict[str, int] = defaultdict(int)
        for gram in grams:
            for candidate in self._grams.get(gram, ()):
                votes[candidate] += 1
        shortlist = sorted(votes, key=lambda c: -votes[c] / (len(grams) + len(_bigrams(c))))[:40]
        best: tuple[float, str] | None = None
        for candidate in shortlist:
            if abs(len(candidate) - len(k)) > max(2, len(k) // 3):
                continue
            similarity = 1 - edit_distance(k, candidate) / max(len(k), len(candidate))
            if best is None or similarity > best[0]:
                best = (similarity, candidate)
        if best is None or best[0] < min_similarity:
            return None
        similarity, candidate = best
        if candidate in self.brand_keys:
            return NameHit("brand", self._spelling(self.brand_keys[candidate]), text, similarity)
        return NameHit("generic", self._generic_for_key(candidate)["name"], text, similarity)

    @staticmethod
    def _spelling(products: list[dict]) -> str:
        return products[0]["name"]

    def _generic_for_key(self, k: str) -> dict:
        # Several generics share a head word (Esomeprazole Magnesium / Sodium): take the commonest.
        return max((self.generics[i] for i in self.generic_keys[k]), key=lambda g: g["brands"])

    def find_in_text(self, text: str, *, fuzzy_similarity: float | None) -> list[NameHit]:
        """Medicine names in a line: longest exact 3/2/1-word names first, then fuzzy single words."""
        spans = list(TOKEN_RE.finditer(text))
        tokens = [m.group(0) for m in spans]
        used = [False] * len(tokens)
        hits: list[NameHit] = []
        for size in (3, 2, 1):
            for start in range(len(tokens) - size + 1):
                if any(used[start:start + size]):
                    continue
                phrase = " ".join(tokens[start:start + size])
                if size == 1 and (tokens[start].lower().rstrip(".") in FORM_ALIASES
                                  or tokens[start].lower() in FREQUENCY or tokens[start].lower() in STOPWORDS):
                    continue
                hit = self.exact(phrase)
                end = spans[start + size - 1].end()
                after = text[end:end + 16]
                if hit is None and (amount := _ATTACHED_AMOUNT.search(phrase)):
                    # OCR can join a name to its strength or to the next table
                    # column ("TAB.CETIRIZINE10", "TAB.PARACETAMOL1").
                    # Look up the complete name first to preserve numbered brands.
                    suffix = amount.group() + after
                    with_unit = STRENGTH_RE.match(suffix)
                    after_form = start > 0 and tokens[start - 1].lower() in FORM_ALIASES
                    bare_amount = amount.group().isdigit() and (after_form or size == len(tokens))
                    stem = phrase[:amount.start()]
                    if with_unit or bare_amount:
                        if size == 1 and (stem.lower() in STOPWORDS or stem.lower() in FORM_ALIASES):
                            continue
                        phrase = stem
                        hit = self.exact(phrase)
                        # A unitless digit may belong to the quantity or dose column.
                        after = suffix if with_unit else ""
                if hit is None and size == 1 and fuzzy_similarity is not None:
                    hit = self.fuzzy(phrase, fuzzy_similarity)
                if hit:
                    hit.tokens = (start, start + size)
                    hit.extra["after"] = after[:16]
                    hits.append(hit)
                    used[start:start + size] = [True] * size
        hits.sort(key=lambda h: h.tokens)
        return hits

    # --- products --------------------------------------------------------------------

    def products_named(self, name: str) -> list[dict]:
        return self.brand_keys.get(key(name), [])

    def choose_product(self, name: str, info: LineInfo, after: str = "") -> tuple[dict | None, list[dict]]:
        """The product a prescription line means (form + strength), and all its variants.
        Returns no single product when the line doesn't say enough to tell them apart."""
        products = self.products_named(name)
        if not products:
            return None, []
        candidates = products
        form_known = strength_known = False
        if info.form:
            wanted = FORM_MATCHES.get(info.form, (info.form.lower(),))
            if info.form in ("Tablet", "Capsule"):  # often written loosely: tablet <-> capsule
                wanted = wanted + FORM_MATCHES["Capsule" if info.form == "Tablet" else "Tablet"]
            same_form = [p for p in candidates if any(w in p["form"].lower() for w in wanted)]
            if same_form:
                candidates, form_known = same_form, True
        number = info.strength_value.split("/")[0] if info.strength_value else None
        bare = re.match(r"\s*-?\s*(\d+(?:\.\d+)?)(?![\d.]*\s*\+)", after)  # "Nexum 20"
        if number is None and bare:
            number = bare.group(1)
        if number:
            same_strength = [p for p in candidates
                             if p["strength"] and re.search(rf"(?<![\d.]){re.escape(number)}(?![\d.])", p["strength"])]
            if same_strength:
                candidates, strength_known = same_strength, True
        unique = {(p["form"], p["strength"]) for p in candidates}
        chosen = candidates[0] if len(unique) == 1 or (form_known and strength_known) else None
        return chosen, products

    def generic(self, generic_id: int | None) -> dict | None:
        return self.generics.get(generic_id) if generic_id is not None else None

    def summary(self, product: dict) -> dict:
        generic = self.generic(product.get("generic_id"))
        return {
            "brand_id": product["id"],
            "name": product["name"],
            "dosage_form": product["form"],
            "strength": product["strength"],
            "generic_name": product["generic"],
            "generic_id": product["generic_id"],
            "manufacturer": product["manufacturer"],
            "price": product["price"],
            "type": product["type"],
            "drug_class": generic["drug_class"] if generic else None,
        }

    def detail(self, brand_id: int) -> dict | None:
        product = self.brand_by_id.get(brand_id)
        if product is None:
            return None
        generic = self.generic(product.get("generic_id"))
        same_generic = [b for b in self.brands
                        if b["generic_id"] == product["generic_id"] and b["id"] != product["id"]
                        and b["form"] == product["form"] and b["strength"] == product["strength"]]
        same_generic.sort(key=lambda b: _price_value(b["price"]))
        maker = self.manufacturers.get(product["manufacturer"] or "")
        return {
            **self.summary(product),
            "pack": product["pack"],
            "other_strengths": [self.summary(b) for b in self.products_named(product["name"]) if b["id"] != product["id"]],
            "alternatives": [self.summary(b) for b in same_generic[:12]],
            "alternatives_total": len(same_generic),
            "manufacturer_info": maker,
            "generic": None if generic is None else {
                "id": generic["id"],
                "name": generic["name"],
                "drug_class": generic["drug_class"],
                "indication": generic["indication"],
                "brand_count": generic["brands"],
                "sections": generic["sections"],
            },
        }

    def generic_detail(self, generic_id: int, limit: int = 60) -> dict | None:
        generic = self.generics.get(generic_id)
        if generic is None:
            return None
        products = sorted((b for b in self.brands if b["generic_id"] == generic_id),
                          key=lambda b: (b["form"], _price_value(b["price"])))
        return {
            "id": generic["id"],
            "name": generic["name"],
            "drug_class": generic["drug_class"],
            "indication": generic["indication"],
            "brand_count": generic["brands"],
            "sections": generic["sections"],
            "products": [self.summary(b) for b in products[:limit]],
            "products_total": len(products),
        }

    def overview(self) -> dict:
        return {
            "products": len(self.brands),
            "brand_names": len(self.brand_keys),
            "generics": len(self.generics),
            "manufacturers": len(self.manufacturers),
            "dosage_forms": len(self.dosage_forms),
            "drug_classes": len(self.drug_classes),
            "indications": len(self.indications),
            "herbal_products": sum(b["type"] == "herbal" for b in self.brands),
        }

    def search(self, query: str, limit: int = 30) -> list[dict]:
        """Brands and generics whose name starts with (or closely matches) the query."""
        k = key(query)
        if len(k) < 2:
            return []
        seen: set[tuple] = set()
        out: list[dict] = []

        def add(product: dict) -> None:
            ident = (product["name"].lower(), product["form"], product["strength"])
            if ident not in seen and len(out) < limit:
                seen.add(ident)
                out.append(self.summary(product))

        for brand_key in sorted(self.brand_keys):
            if brand_key.startswith(k):
                for product in self.brand_keys[brand_key]:
                    add(product)
        generic_ids = {gid for gk, ids in self.generic_keys.items() if gk.startswith(k) for gid in ids}
        for product in self.brands:
            if len(out) >= limit:
                break
            if product["generic_id"] in generic_ids:
                add(product)
        if not out:
            hit = self.fuzzy(query, 0.7)
            if hit and hit.kind == "brand":
                for product in self.products_named(hit.name):
                    add(product)
            elif hit:
                ids = set(self.generic_keys.get(key(hit.name), []))
                for product in self.brands:
                    if product["generic_id"] in ids:
                        add(product)
        return out


def _price_value(price: str | None) -> float:
    match = re.search(r"৳\s*([\d,]+(?:\.\d+)?)", price or "")
    return float(match.group(1).replace(",", "")) if match else float("inf")


def available() -> bool:
    return DATA_PATH.exists()


@lru_cache(maxsize=1)
def catalog() -> MedicineCatalog:
    return MedicineCatalog.load()
