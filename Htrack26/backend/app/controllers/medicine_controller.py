"""Bangladesh medicine catalog (BD Medicines dataset): search, products, generics.

Reference data only - no patient data. Open to signed-in patients and verified doctors."""

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool

from app.controllers.deps import CurrentUser, VerifiedDoctor
from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.ml import medicines
from app.views.response import success

router = APIRouter(tags=["Medicines"])


def _catalog() -> medicines.MedicineCatalog:
    if not medicines.available():
        raise ServiceUnavailableError("The medicine catalog is missing. Run ml/medicines/build_medicine_catalog.py.")
    return medicines.catalog()


async def _overview() -> dict:
    catalog = await run_in_threadpool(_catalog)
    return success("Medicine catalog.", **catalog.overview())


async def _search(q: str, limit: int) -> dict:
    catalog = await run_in_threadpool(_catalog)
    results = await run_in_threadpool(catalog.search, q, limit)
    return success("Medicines found." if results else "No medicines match.", query=q, results=results)


async def _product(brand_id: int) -> dict:
    detail = (await run_in_threadpool(_catalog)).detail(brand_id)
    if detail is None:
        raise NotFoundError("Medicine not found.")
    return success("Medicine details.", medicine=detail)


async def _generic(generic_id: int) -> dict:
    detail = (await run_in_threadpool(_catalog)).generic_detail(generic_id)
    if detail is None:
        raise NotFoundError("Generic not found.")
    return success("Generic details.", generic=detail)


SearchText = Query(min_length=2, max_length=80)
Limit = Query(default=30, ge=1, le=100)


@router.get("/auth/medicines")
async def patient_overview(_: CurrentUser):
    return await _overview()


@router.get("/auth/medicines/search")
async def patient_search(_: CurrentUser, q: str = SearchText, limit: int = Limit):
    return await _search(q, limit)


@router.get("/auth/medicines/generics/{generic_id}")
async def patient_generic(generic_id: int, _: CurrentUser):
    return await _generic(generic_id)


@router.get("/auth/medicines/{brand_id}")
async def patient_product(brand_id: int, _: CurrentUser):
    return await _product(brand_id)


@router.get("/doctor/medicines")
async def doctor_overview(_: VerifiedDoctor):
    return await _overview()


@router.get("/doctor/medicines/search")
async def doctor_search(_: VerifiedDoctor, q: str = SearchText, limit: int = Limit):
    return await _search(q, limit)


@router.get("/doctor/medicines/generics/{generic_id}")
async def doctor_generic(generic_id: int, _: VerifiedDoctor):
    return await _generic(generic_id)


@router.get("/doctor/medicines/{brand_id}")
async def doctor_product(brand_id: int, _: VerifiedDoctor):
    return await _product(brand_id)
