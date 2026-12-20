"""Build the offline Bangladesh medicine catalog used by the backend.

Reads every CSV in the "BD Medicines" folder (next to Htrack26/ by default):
  medicine.csv      brand products: generic, strength, dosage form, manufacturer, price
  generic.csv       generic monographs: drug class, indication, dosage, side effects, ...
  dosage form.csv   dosage forms with brand counts
  drug class.csv    drug classes with generic counts
  indication.csv    indications with generic counts
  manufacturer.csv  manufacturers with generic and brand counts

and writes backend/app/ml/data/bd_medicines.json.gz (HTML turned into plain text).

    python ml/medicines/build_medicine_catalog.py [--source "path/to/BD Medicines"]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import html
import json
import re
from pathlib import Path

HTRACK = Path(__file__).resolve().parents[2]
SOURCE = HTRACK.parent / "BD Medicines"
OUT = HTRACK / "backend" / "app" / "ml" / "data" / "bd_medicines.json.gz"

# generic.csv column -> section key shown in the app
SECTIONS = {
    "indication description": "indications",
    "therapeutic class description": "therapeutic_class",
    "pharmacology description": "pharmacology",
    "dosage description": "dosage",
    "administration description": "administration",
    "interaction description": "interactions",
    "contraindications description": "contraindications",
    "side effects description": "side_effects",
    "pregnancy and lactation description": "pregnancy_and_lactation",
    "precautions description": "precautions",
    "pediatric usage description": "pediatric_use",
    "overdose effects description": "overdose",
    "duration of treatment description": "duration_of_treatment",
    "reconstitution description": "reconstitution",
    "storage conditions description": "storage",
}


def html_to_text(value: str) -> str:
    """Monograph HTML -> readable plain text with line breaks and bullets."""
    if not value:
        return ""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", value)
    text = re.sub(r"(?i)<li[^>]*>", "\n• ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</ul>|</ol>|</h\d>|</tr>|<p[^>]*>|<div[^>]*>", "\n", text)
    text = re.sub(r"(?i)</t[dh]>", "  ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line.startswith("• ") and out and not out[-1]:
            out.pop()  # no blank line between bullets
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _int(value: str) -> int | None:
    try:
        return int(str(value).strip())
    except ValueError:
        return None


def _price(container: str) -> str | None:
    text = re.sub(r"\s+", " ", (container or "").strip().strip(","))
    return text or None


def build(source: Path) -> dict:
    csv.field_size_limit(2**31 - 1)
    generics_rows = _rows(source / "generic.csv")
    generics: dict[str, dict] = {}
    by_name: dict[str, str] = {}
    for row in generics_rows:
        gid = row["generic id"].strip()
        sections = {key: html_to_text(row.get(column, "")) for column, key in SECTIONS.items()}
        generics[gid] = {
            "id": int(gid),
            "name": row["generic name"].strip(),
            "drug_class": row.get("drug class", "").strip() or None,
            "indication": row.get("indication", "").strip() or None,
            "monograph_link": row.get("monograph link", "").strip() or None,
            "sections": {k: v for k, v in sections.items() if v},
            "brands": 0,
        }
        by_name[row["generic name"].strip().lower()] = gid

    brands = []
    for row in _rows(source / "medicine.csv"):
        gid = by_name.get(row["generic"].strip().lower())
        if gid:
            generics[gid]["brands"] += 1
        brands.append({
            "id": _int(row["brand id"]),
            "name": row["brand name"].strip(),
            "type": row["type"].strip(),
            "form": row["dosage form"].strip(),
            "generic": row["generic"].strip(),
            "generic_id": int(gid) if gid else None,
            "strength": row["strength"].strip() or None,
            "manufacturer": row["manufacturer"].strip() or None,
            "price": _price(row.get("package container", "")),
            "pack": _price(row.get("Package Size", "")),
        })

    def simple(name: str, columns: dict[str, str]) -> list[dict]:
        out = []
        for row in _rows(source / name):
            out.append({key: (_int(row[col]) if key.endswith(("id", "count")) else row[col].strip())
                        for key, col in columns.items()})
        return out

    return {
        "source": "BD Medicines (medicine, generic, dosage form, drug class, indication, manufacturer CSVs)",
        "brands": brands,
        "generics": list(generics.values()),
        "dosage_forms": simple("dosage form.csv", {"id": "dosage form id", "name": "dosage form name",
                                                   "brand_count": "brand names count"}),
        "drug_classes": simple("drug class.csv", {"id": "drug class id", "name": "drug class name",
                                                  "generic_count": "generics count"}),
        "indications": simple("indication.csv", {"id": "indication id", "name": "indication name",
                                                 "generic_count": "generics count"}),
        "manufacturers": simple("manufacturer.csv", {"id": "manufacturer id", "name": "manufacturer name",
                                                     "generic_count": "generics count",
                                                     "brand_count": "brand names count"}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    catalog = build(args.source)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.out, "wt", encoding="utf-8") as handle:
        json.dump(catalog, handle, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(catalog['brands'])} products, {len(catalog['generics'])} generics, "
          f"{len(catalog['dosage_forms'])} dosage forms, {len(catalog['drug_classes'])} drug classes, "
          f"{len(catalog['indications'])} indications, {len(catalog['manufacturers'])} manufacturers "
          f"-> {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
