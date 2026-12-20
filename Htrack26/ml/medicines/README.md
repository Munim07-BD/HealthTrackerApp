# Bangladesh medicine catalog

`build_medicine_catalog.py` turns the **BD Medicines** CSV folder (next to `Htrack26/`) into
`backend/app/ml/data/bd_medicines.json.gz`, which the backend loads offline.

| CSV | Used for |
|---|---|
| `medicine.csv` (21,714 products, 13,931 brand names) | brand, dosage form, strength, generic, manufacturer, price, pack |
| `generic.csv` (1,711 generics) | drug class, and prescribing information: indications, dosage, how to take, side effects, contraindications, precautions, pregnancy & breastfeeding, interactions, children, overdose, storage, pharmacology. The HTML is converted to plain text. |
| `dosage form.csv`, `drug class.csv`, `indication.csv`, `manufacturer.csv` | lookup lists and counts |

```bash
python ml/medicines/build_medicine_catalog.py            # rebuild after updating the CSVs
```

## How the app uses it

- **Prescription reader** (`backend/app/services/prescription_reader.py`) reads **typed and handwritten** prescriptions:
  - It finds brand and generic names of one to three words, e.g. "Napa Extend" or "Maxpro MUPS".
  - It works out the details written on the same line:
    - dosage form (Tab, Cap, Syp, Inj and others)
    - strength (500 mg)
    - dose pattern, e.g. 1+0+1, including Bangla digits
    - frequency (OD, BD, TDS)
    - meal timing (after meal, a/c, p/c, খাবার পরে)
    - duration (7 days, ১৪ দিন)
  - From these it picks the exact product and its price.
- **Medicines pages** (patients: `/medicines`, doctors: `/doctor/medicines`) let you:
  - search every brand and generic
  - see product details with the full prescribing information
  - see other strengths of the same brand
  - see the same medicine from other companies, cheapest first

The API endpoints are under `/api/auth/medicines` (patients) and `/api/doctor/medicines` (verified doctors):

- `GET /medicines` returns the overview
- `GET /medicines/search?q=` searches brands and generics
- `GET /medicines/{brand_id}` returns a product
- `GET /medicines/generics/{generic_id}` returns a generic
