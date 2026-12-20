"""Htrack26 FastAPI application entrypoint.

Run from the backend/ directory:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.controllers.router import api_router
from app.core import file_crypto
from app.core.config import settings
from app.core.exceptions import AppError
from app.db.session import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    file_crypto.encrypt_existing_files()  # reports saved before encryption existed
    yield


app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    lifespan=lifespan,
)

# Largest request accepted: one report upload plus room for the form fields.
MAX_REQUEST_BYTES = settings.max_upload_bytes + 512 * 1024


# Declared before CORS is added, so it runs inside it and even a refused
# request still carries CORS headers the browser can read.
@app.middleware("http")
async def basic_protection(request: Request, call_next):
    """Refuse oversized requests early and send cautious response headers."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_REQUEST_BYTES:
        return JSONResponse(
            status_code=413,
            content={"detail": f"The request is larger than the {settings.max_upload_mb} MB limit."},
        )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        # Health data must never be kept in shared or browser caches.
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})


@app.get("/", tags=["Health"])
def home():
    return {
        "project": "Htrack26",
        "message": "Htrack26 backend is running",
        "status": "success",
    }


app.include_router(api_router)
