"""The logged-in patient's doctor sharing: find doctors, share, revoke, referrals, access log."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.controllers.deps import CurrentUser, PageQuery, service
from app.models.doctor import GrantCreate
from app.services.sharing_service import SharingService
from app.views.doctor import LogEntryView, doctors_view, grant_response, sharing_view
from app.views.response import paginated

router = APIRouter(prefix="/auth", tags=["Doctor sharing"])

SearchTerm = Annotated[str | None, Query(max_length=120)]


@router.get("/doctors")
def search_doctors(
    current: CurrentUser,
    q: SearchTerm = None,
    specialty: SearchTerm = None,
    sharing: SharingService = service(SharingService),
):
    return doctors_view(sharing.search_doctors(q, specialty))


@router.get("/sharing")
def sharing_overview(current: CurrentUser, sharing: SharingService = service(SharingService)):
    return sharing_view(sharing.overview(current.patient_id))


@router.post("/sharing", status_code=status.HTTP_201_CREATED)
def share_with_doctor(
    data: GrantCreate, current: CurrentUser, sharing: SharingService = service(SharingService)
):
    return grant_response("Access granted.", sharing.share(current.patient_id, data))


@router.post("/sharing/{grant_id}/revoke")
def revoke_access(grant_id: int, current: CurrentUser, sharing: SharingService = service(SharingService)):
    return grant_response("Access ended.", sharing.revoke(current.patient_id, grant_id))


@router.post("/sharing/{grant_id}/approve")
def approve_referral(grant_id: int, current: CurrentUser, sharing: SharingService = service(SharingService)):
    return grant_response("Referral approved.", sharing.approve_referral(current.patient_id, grant_id))


@router.post("/sharing/{grant_id}/decline")
def decline_referral(grant_id: int, current: CurrentUser, sharing: SharingService = service(SharingService)):
    return grant_response("Referral declined.", sharing.decline_referral(current.patient_id, grant_id))


@router.get("/access-log")
def access_log(current: CurrentUser, page: PageQuery, sharing: SharingService = service(SharingService)):
    return paginated("entries", sharing.access_log(current.patient_id, page.limit, page.offset), LogEntryView)
