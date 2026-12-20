# Htrack26 backend (FastAPI) image
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-eng \
       libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies first so this layer is cached between code changes.
COPY requirements.txt requirements-ocr.txt ./
# requirements-ocr.txt: RapidOCR, which the prescription reader needs to find the
# text lines in a photo (lab reports use Tesseract). libgl1/libglib2.0 are for OpenCV.
RUN pip install -r requirements.txt -r requirements-ocr.txt

# Application code
COPY app ./app

# Run as a non-root user; data/ and uploads/ are mounted as volumes.
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/data /app/uploads \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
