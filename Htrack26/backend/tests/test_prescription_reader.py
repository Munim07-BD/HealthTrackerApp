"""Handwritten prescription reader: shared preprocessing, decoding, lexicon and API."""

import csv
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.ml import handwriting, medicines
from app.ml.medicines import parse_line
from app.ml.handwriting import CHARSET, HEIGHT, WIDTH, Lexicon, greedy_decode, preprocess

BD_TEST = Path(__file__).resolve().parents[3] / "Doctor’s Handwritten Prescription BD dataset" / "Testing"


def _headers(client, name="Reader Patient"):
    patient = client.post("/api/auth/register", json={"full_name": name, "password": "patientpass1"}).json()["patient"]
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_preprocess_crops_ink_and_normalises():
    image = Image.new("RGB", (300, 120), (200, 200, 200))
    ImageDraw.Draw(image).ellipse((100, 30, 160, 90), outline=(20, 20, 20), width=6)  # a short "o"
    array = preprocess(image)
    assert array.shape == (1, HEIGHT, WIDTH) and array.dtype == np.float32
    assert array.max() > 0.9  # ink is bright
    assert array[0, :, -10:].max() < 0.1  # padding on the right is empty background


def test_greedy_decode_collapses_repeats_and_blanks():
    def index(ch):
        return CHARSET.index(ch) + 1

    steps = [index("n"), index("n"), 0, index("a"), index("p"), 0, index("a"), 0]
    probs = np.full((len(steps), len(CHARSET) + 1), 0.001, dtype=np.float32)
    for t, k in enumerate(steps):
        probs[t, k] = 0.99
    text, confidence = greedy_decode(probs)
    assert text == "napa" and confidence > 0.9


def test_lexicon_snaps_close_readings_only():
    lexicon = Lexicon({"Napa": "Paracetamol", "Nexum": None, "Montair": "Montelukast"})
    assert lexicon.match("napa").name == "Napa" and lexicon.match("napa").generic == "Paracetamol"
    near = lexicon.match("montaii")
    assert near.name == "Montair" and near.distance == 1
    assert lexicon.match("zzzzzz") is None


def test_reader_requires_login_and_an_image(client):
    files = {"file": ("p.png", b"not really", "image/png")}
    assert client.post("/api/auth/prescriptions/read-handwriting", files=files).status_code == 401
    headers = _headers(client, "Reader Validation")
    pdf = {"file": ("p.pdf", b"%PDF-1.4", "application/pdf")}
    if handwriting.model_available():
        assert client.post("/api/auth/prescriptions/read-handwriting", headers=headers, files=pdf).status_code == 422
        broken = client.post("/api/auth/prescriptions/read-handwriting", headers=headers, files=files)
        assert broken.status_code == 422


@pytest.mark.skipif(not handwriting.model_available() or not BD_TEST.exists(),
                    reason="needs the trained model and the BD prescription test set")
def test_reader_recognises_dataset_words(client):
    headers = _headers(client, "Reader Dataset")
    with (BD_TEST / "testing_labels.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))[::40][:12]  # a spread of different medicines
    correct = 0
    for row in rows:
        content = (BD_TEST / "testing_words" / row["IMAGE"]).read_bytes()
        response = client.post("/api/auth/prescriptions/read-handwriting", headers=headers,
                               files={"file": (row["IMAGE"], content, "image/png")})
        if response.status_code == 422 and "read clearly" in response.text:
            continue  # an illegible scribble is refused rather than guessed
        assert response.status_code == 200, response.text
        body = response.json()
        assert "disclaimer" in body and isinstance(body["lines"], list)
        names = [m["name"].lower() for m in body["medicines"]]
        correct += row["MEDICINE_NAME"].lower() in names
        if names and names[0] == row["MEDICINE_NAME"].lower():
            assert body["medicines"][0]["generic_name"] == row["GENERIC_NAME"]
    assert correct >= len(rows) * 0.6, f"only {correct}/{len(rows)} read correctly"


@pytest.mark.skipif(not handwriting.model_available() or not BD_TEST.exists(),
                    reason="needs the trained model and the BD prescription test set")
def test_doctor_reader_is_for_verified_doctors_only(client):
    from tests.test_doctor_portal import _doctor

    content = (BD_TEST / "testing_words" / "0.png").read_bytes()  # "Aceta"
    files = {"file": ("0.png", content, "image/png")}
    url = "/api/doctor/prescriptions/read-handwriting"
    assert client.post(url, files=files).status_code == 401

    _, pending = _doctor(client, "reader.pending@test.org", "Pat Pending", approve=False)
    assert client.post(url, headers=pending, files=files).status_code == 403

    _, verified = _doctor(client, "reader.verified@test.org", "Vera Verified")
    response = client.post(url, headers=verified, files=files)
    assert response.status_code == 200, response.text
    assert response.json()["medicines"][0]["generic_name"] == "Paracetamol"


def _rapidocr_installed() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def _circuit_diagram(seed=3) -> Image.Image:
    import random

    rng = random.Random(seed)
    image = Image.new("RGB", (1200, 900), "white")
    draw = ImageDraw.Draw(image)
    for _ in range(90):
        x, y = rng.randint(20, 1100), rng.randint(20, 800)
        if rng.random() < 0.5:
            draw.line((x, y, x + rng.randint(60, 400), y), fill="black", width=2)
        else:
            draw.line((x, y, x, y + rng.randint(60, 400)), fill="black", width=2)
        draw.rectangle((x, y, x + 30, y + 22), outline="black")
    draw.text((40, 860), "Az  Fexo  Ace", fill="black")  # stray labels must not become medicines
    return image


@pytest.mark.parametrize("detect_handwriting", [True, False])
def test_page_layout_counts_detected_handwriting_even_without_print_text(monkeypatch, detect_handwriting):
    from app.services import prescription_reader as reader, report_extraction

    page = Image.new("RGB", (360, 480), "#d8be64")
    draw = ImageDraw.Draw(page)
    boxes = []
    for y in (50, 130, 210, 290, 370):
        boxes.append([[80, y], [230, y], [230, y + 20], [80, y + 20]])
        for x in range(85, 220, 12):
            draw.arc((x, y + 2, x + 12, y + 17), 20, 280, fill="black", width=2)

    def engine(pixels, *, use_rec=True, use_cls=True):
        if use_rec:
            return [(boxes[0], "Clinic", 0.99)], None
        assert not use_cls
        return (boxes if detect_handwriting else boxes[:1]), None

    monkeypatch.setattr(report_extraction, "_rapid_ocr", lambda: engine)
    if not detect_handwriting:
        with pytest.raises(reader.UnprocessableError, match="doesn't look like a prescription"):
            reader._detect_lines(page)
        return
    rows = reader._detect_lines(page)
    assert [(len(crops), text, score) for crops, text, score, _ in rows] == (
        [(1, "Clinic", 0.99)] + [(1, "", 0.0)] * (len(boxes) - 1)
    )


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_small_page_with_separate_rows_uses_page_reader(monkeypatch):
    from app.services import prescription_reader as reader

    page = Image.new("RGB", (360, 480), "white")
    boxes = [(10, 10, 100, 28), (10, 100, 100, 118)]
    monkeypatch.setattr(handwriting, "model_available", lambda: True)
    monkeypatch.setattr(handwriting, "recognizer", lambda: object())
    monkeypatch.setattr(reader, "_word_ocr", lambda image: (boxes, "Clinic Napa", 0.99))
    monkeypatch.setattr(reader, "_detect_lines", lambda image: [
        ([page], "Clinic", 0.99, (10, 10)), ([page], "Tab. Napa", 0.99, (100, 10)),
    ])
    result = reader.read_prescription(_png(page), "image/png")
    assert [line["text"] for line in result["lines"]] == ["Clinic", "Tab. Napa"]


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_a_similar_handwritten_name_keeps_its_actual_spelling_and_needs_evidence():
    from app.services.prescription_reader import _read_line

    reading = handwriting.WordReading("clavuset", 0.86, handwriting.LexiconMatch("Clavusef", None, 1, 0.875))

    class WordModel:
        def read_words(self, words):
            return [reading]

    model = WordModel()
    assert _read_line("", 0.0, [], model)[0] == []
    records, line = _read_line("elavuset", 0.7, [], model)
    assert line["text"] == "clavuset"
    assert [(r["name"], r["read_as"], r["similarity"]) for r in records] == [
        ("Clavusef", "clavuset", 0.88),
    ]


@pytest.mark.skipif(not handwriting.model_available() or not _rapidocr_installed(),
                    reason="needs the trained model and RapidOCR")
@pytest.mark.parametrize("picture", ["circuit", "small circuit", "photo"])
def test_reader_rejects_pictures_that_are_not_prescriptions(client, picture):
    headers = _headers(client, f"Reader Reject {picture}")
    if picture == "circuit":
        image = _circuit_diagram()
    elif picture == "small circuit":
        image = _circuit_diagram().resize((440, 330))
    else:
        rng = np.random.default_rng(1)
        image = Image.fromarray((rng.random((600, 800, 3)) * 90 + 80).astype(np.uint8))
    response = client.post("/api/auth/prescriptions/read-handwriting", headers=headers,
                           files={"file": ("x.png", _png(image), "image/png")})
    assert response.status_code == 422, response.text
    assert "doesn't look like a prescription" in response.text


def _typed_prescription() -> Image.Image:
    from PIL import ImageFont

    try:
        font, bold = ImageFont.truetype("arial.ttf", 30), ImageFont.truetype("arialbd.ttf", 40)
    except OSError:
        pytest.skip("needs the Arial font to draw a typed prescription")
    page = Image.new("RGB", (1240, 1100), "white")
    draw = ImageDraw.Draw(page)
    draw.text((60, 40), "Dr. Farhana Islam", fill="black", font=bold)
    draw.text((60, 95), "MBBS, FCPS (Medicine)  |  City Care Clinic, Dhaka", fill="black", font=font)
    draw.line((60, 150, 1180, 150), fill="black", width=3)
    draw.text((60, 175), "Name: Rahim Uddin     Age: 45 Y     Date: 07/12/2026", fill="black", font=font)
    items = ["1. Tab. Napa Extend 665 mg      1+0+1   after meal   x 7 days",
             "2. Cap. Nexum 20 mg      1+0+1   before meal   14 days",
             "3. Syp. Ambrox 15 mg/5 ml      2 tsf TDS   5 days",
             "4. Tab. Montair 10 mg      0+0+1   1 month"]
    for i, text in enumerate(items):
        draw.text((90, 290 + i * 75), text, fill="black", font=font)
    draw.text((60, 640), "Advice: Drink plenty of water. Follow up after 7 days.", fill="black", font=font)
    return page


@pytest.mark.skipif(not handwriting.model_available() or not _rapidocr_installed() or not medicines.available(),
                    reason="needs the trained model, RapidOCR and the medicine catalog")
def test_reader_reads_a_typed_prescription_with_products_and_doses(client):
    headers = _headers(client, "Reader Typed")
    response = client.post("/api/auth/prescriptions/read-handwriting", headers=headers,
                           files={"file": ("rx.png", _png(_typed_prescription()), "image/png")})
    assert response.status_code == 200, response.text
    found = {m["name"]: m for m in response.json()["medicines"]}
    assert list(found) == ["Napa Extend", "Nexum", "Ambrox", "Montair"]  # in prescription order, nothing extra
    napa = found["Napa Extend"]
    assert napa["generic_name"] == "Paracetamol" and napa["source"] == "printed"
    assert napa["product"]["strength"] == "665 mg" and "Tablet" in napa["product"]["dosage_form"]
    assert napa["instructions"]["dose"] == "1+0+1" and napa["instructions"]["timing"] == "after meals"
    assert napa["instructions"]["duration"] == "7 days"
    assert found["Nexum"]["product"]["strength"] == "20 mg"
    assert found["Ambrox"]["instructions"]["frequency"] == "three times daily"
    assert found["Montair"]["instructions"]["dose_meaning"] == "1 at night"


def test_parse_line_understands_prescription_shorthand():
    info = parse_line("Tab. Nexum 20 mg ১+০+১ খাবার আগে ১৪ দিন")
    assert (info.form, info.strength, info.dose, info.timing, info.duration) == (
        "Tablet", "20 mg", "1+0+1", "before meals", "14 days")
    info = parse_line("Inj. Ceftriaxone 1 gm IV BD x 5 days")
    assert (info.form, info.strength, info.frequency, info.duration) == ("Injection", "1 g", "twice daily", "5 days")
    assert not parse_line("Dr. A. Rahman, MBBS - City Clinic").has_context


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_catalog_finds_brands_generics_and_the_right_product():
    catalog = medicines.catalog()
    hits = catalog.find_in_text("Tab. Napa Extend 665 mg 1+0+1", fuzzy_similarity=0.88)
    assert [(h.kind, h.name) for h in hits] == [("brand", "Napa Extend")]
    product, variants = catalog.choose_product("Nexum", parse_line("Tab. Nexum 20"), " 20")
    assert product["strength"] == "20 mg" and len(variants) == 3
    assert catalog.fuzzy("Esomeprazol", 0.85).name == "Esomeprazole"
    assert catalog.find_in_text("Drink plenty of water", fuzzy_similarity=0.88) == []


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
@pytest.mark.parametrize(("line", "name", "read_as"), [
    ("TAB.CETIRIZINE10 1 0-0-1 After 5 5", "Cetirizine", "CETIRIZINE"),
    ("TAB.PARACETAMOL1 1-1-1 After 3 9", "Paracetamol", "PARACETAMOL"),
    ("Napa Extend665mg", "Napa Extend", "Napa Extend"),
    ("Tab. Cetrizine10", "Cetirizine", "Cetrizine"),
    ("Tab. Demox500", "Demox-500", "Demox500"),
    ("Tab. D3", "D3", "D3"),
])
def test_catalog_reads_names_next_to_numbers(line, name, read_as):
    hits = medicines.catalog().find_in_text(line, fuzzy_similarity=0.88)
    assert [(hit.name, hit.read_as) for hit in hits] == [(name, read_as)]
    if line.startswith("TAB."):
        assert hits[0].similarity == 1
        assert hits[0].extra["after"] == ""  # no unit to distinguish strength from a table count


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_handwriting_frequency_does_not_turn_a_printed_conjunction_into_a_medicine():
    from app.services.prescription_reader import _read_line

    class WordModel:
        def read_words(self, words):
            return [handwriting.WordReading("bd", 0.9, None)]

    assert _read_line("Phone or address", 0.89, [], WordModel())[0] == []
    records, _ = _read_line("Tab. OR 500 mg", 0.99, [], WordModel())
    assert [record["name"] for record in records] == ["OR"]


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_medicine_catalog_endpoints(client):
    assert client.get("/api/auth/medicines/search", params={"q": "napa"}).status_code == 401
    headers = _headers(client, "Catalog Patient")
    overview = client.get("/api/auth/medicines", headers=headers).json()
    assert overview["products"] > 20000 and overview["generics"] > 1500
    results = client.get("/api/auth/medicines/search", params={"q": "napa"}, headers=headers).json()["results"]
    napa = next(r for r in results if r["name"] == "Napa" and r["dosage_form"] == "Tablet")
    assert napa["generic_name"] == "Paracetamol"
    detail = client.get(f"/api/auth/medicines/{napa['brand_id']}", headers=headers).json()["medicine"]
    assert detail["generic"]["name"] == "Paracetamol" and "dosage" in detail["generic"]["sections"]
    assert detail["alternatives_total"] > 10 and all(a["strength"] == napa["strength"] for a in detail["alternatives"])
    generic = client.get(f"/api/auth/medicines/generics/{napa['generic_id']}", headers=headers).json()["generic"]
    assert generic["products_total"] > 100 and "side_effects" in generic["sections"]
    assert client.get("/api/auth/medicines/999999999", headers=headers).status_code == 404


# What the text engine read from a small photo of a printed lab report (a random
# blood sugar result). It was once taken for a prescription and gave Histacin,
# Fenodin and Vitabion "for 1050 days" (1050 was the registration number).
LAB_REPORT_LINES = [
    "Regd.No.X0cX54826XX", "LabsmartSoftware 911234567890", "SampleLetterhead hetpswwwyourtabnameiny",
    "Mr.Saubhik Bhaumik", "11/11202412:25PM",
    "Felendly feg na. AgoSe -27YRS/M :1050 D. Sachin.Patt guee Colednton Fegotetoe :110024 1002452:29F",
    "BIOCHEMISTRY", "TEST", "VALUE UNIT REFERENCE", "RANDOM BLOOO SUGAR rgid", "70-140",
    "According to ADA guideines", "Normal 10140", "Pr-Dabetas 140200", "M.SachinShans", "Dt.A.K.Ashars",
    "NOTWALIDFOEMEDICOLEOALPURPOSA",
]


def test_lab_reports_are_not_read_as_prescriptions():
    from app.services.prescription_reader import _looks_like_lab_report

    assert _looks_like_lab_report(LAB_REPORT_LINES)
    prescription = ["Dr. Farhana Islam", "MBBS, FCPS (Medicine)", "Rx",
                    "1. Tab. Napa Extend 665 mg 1+0+1 after meal x 7 days",
                    "2. Cap. Nexum 20 mg 1+0+1 before meal 14 days",
                    "Advice: CBC, RBS, serum creatinine test after 1 month"]
    assert not _looks_like_lab_report(prescription)


def test_durations_must_be_believable():
    assert parse_line("Felendly :1050 D. Sachin").duration is None   # registration number and an initial
    assert parse_line("Reg. no. 1050 days").duration is None
    assert parse_line("for 500 days").duration is None
    assert parse_line("Tab. Napa 500 mg x 7 days.").duration == "7 days"
    assert parse_line("Cap. Nexum 20 mg 7d").duration == "7 days"


@pytest.mark.skipif(not medicines.available(), reason="needs the medicine catalog")
def test_names_in_long_handwritten_lines_need_a_dose_or_form():
    from app.services.prescription_reader import _record

    catalog = medicines.catalog()
    gibberish = "moon aono aixgtin cas Fenodin Fexo a camo histacin moir tetiozan fioin"
    hits = catalog.find_in_text(gibberish, fuzzy_similarity=0.82)
    assert hits  # the words do look like medicine names...
    assert [r for h in hits if (r := _record(h, parse_line(gibberish), "handwriting", 0.7, gibberish))] == []
    line = "Tab Histacin 4 mg 1+0+1 5 days"
    found = [r for h in catalog.find_in_text(line, fuzzy_similarity=0.82)
             if (r := _record(h, parse_line(line), "handwriting", 0.7, line))]
    assert [r["name"] for r in found] == ["Histacin"]  # ...but only a real medicine line counts
