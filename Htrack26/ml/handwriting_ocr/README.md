# Handwritten prescription recognizer

Reads handwritten medicine names. It is trained on two Bangladeshi prescription
word-image datasets and runs offline inside the backend through ONNX Runtime.
Running it needs no GPU and no internet.

| Dataset | Images | Labels | Used for |
|---|---|---|---|
| Doctor's Handwritten Prescription BD dataset | 3,120 train / 780 val / 780 test | 78 medicine names, each with its generic name | train, val, test, brand→generic lookup |
| RxHandBD | 4,463 train / 1,115 test | about 1,500 names, dosages and other prescription words | train (every 10th image held out for validation), test |

## Model

- CRNN: a 6-layer CNN followed by a 2-layer BiLSTM, trained with CTC loss.
- Input is a 48×192 grayscale word crop. Output is 48 time steps over 45 characters, using lower-case letters, digits and ` %()-./?`.
- It reads character by character, so it can also read names that never appeared in training. About two-thirds of the RxHandBD test labels are unseen.
- Each reading is then matched against a lexicon of known names (edit distance ≤ 34 % of the name length). BD dataset names also get their generic name.
- Preprocessing lives in `backend/app/ml/handwriting.py`, shared by training and the backend, so both prepare images the same way:
  - grayscale and autocontrast
  - crop to the ink using Otsu thresholding
  - resize to height 48 with the aspect ratio kept
  - pad on the right
- Training augmentation:
  - rotation and shear
  - thicker or thinner strokes
  - blur
  - horizontal stretch from ×0.75 to ×1.6 (the RxHandBD crops were squashed into 128×128)
  - contrast changes and noise

## Train

```bash
# once: a Python 3.12 environment with PyTorch (CUDA build if you have an NVIDIA GPU)
python -m venv .venv-train
.venv-train/Scripts/pip install -r ml/handwriting_ocr/requirements-train.txt --extra-index-url https://download.pytorch.org/whl/cu124

# from the Htrack26 folder; the dataset folders sit next to Htrack26/
.venv-train/Scripts/python ml/handwriting_ocr/train.py            # 80 epochs, about 55 min on an RTX 3050 Ti
.venv-train/Scripts/python ml/handwriting_ocr/train.py --lexicon-only   # only rebuild the name list
```

Outputs are written to `backend/app/ml/models/`:

- `rx_handwriting.onnx`: the model, about 26 MB
- `rx_lexicon.json`: known names, with generic names where known
- `rx_metrics.json`: CER and word accuracy on both test sets. These are measured with a lexicon built from training names only, so names seen only at test time get no help from it.

## In the app

Patient → **Prescriptions → Read a handwritten prescription** (`/prescriptions/read`).
The backend endpoints are:

- `POST /api/auth/prescriptions/read-handwriting` for patients
- `POST /api/doctor/prescriptions/read-handwriting` for verified doctors

How an image is handled:

- **A single cropped word** is read directly.
- **A full prescription photo** is first split into text lines by the offline RapidOCR detector (`requirements-ocr.txt`). Each line is cut into words, and each word is read by this model. RapidOCR's printed-text reading of each line is also matched against the lexicon.

The image is processed in memory and never stored. Results come with a reminder to check them against the original prescription.
