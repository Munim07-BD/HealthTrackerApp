"""Doctor portal: patients with active access, test graphs, notes, prescriptions,
medical reports, colleagues and referrals.

Every route needs a verified doctor. Access to each patient is checked in the service.
"""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response

from app.controllers.deps import DbSession, PageQuery, VerifiedDoctor
from app.models.doctor import ColleagueAdd, NoteCreate, ReferralCreate
from app.services.doctor_portal_service import DoctorPortalService
from app.views.doctor import (
    NoteView,
    doctors_view,
    my_access_view,
    grant_response,
    patient_cards_view,
    patient_overview_view,
    prescriptions_view,
    referrals_view,
    reports_view,
    test_detail_view,
)
from app.views.response import render, success

router = APIRouter(prefix="/doctor", tags=["Doctor portal"])


def _portal(db: DbSession, doctor: VerifiedDoctor) -> DoctorPortalService:
    return DoctorPortalService(db, doctor)


Portal = Annotated[DoctorPortalService, Depends(_portal)]
SearchTerm = Annotated[str | None, Query(max_length=120)]


@router.get("/patients")
def list_patients(portal: Portal, q: SearchTerm = None):
    return patient_cards_view(portal.patient_cards(q))


@router.get("/patients/{patient_id}")
def patient_overview(patient_id: int, portal: Portal):
    return patient_overview_view(portal.overview(patient_id))


@router.get("/patients/{patient_id}/test")
def test_detail(patient_id: int, portal: Portal, name: str = Query(min_length=1, max_length=100)):
    return test_detail_view(portal.test_detail(patient_id, name))


@router.post("/patients/{patient_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(patient_id: int, data: NoteCreate, portal: Portal):
    return success("Note saved.", note=render(NoteView, portal.add_note(patient_id, data)))


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, portal: Portal):
    portal.delete_note(note_id)
    return success("Note deleted.")


@router.get("/prescription-access")
def my_prescription_access(portal: Portal):
    return success(prescription_access=my_access_view(portal.prescription_access()))


@router.get("/patients/{patient_id}/prescriptions")
def patient_prescriptions(patient_id: int, portal: Portal, page: PageQuery):
    """Only while the patient shares data with this doctor AND inside the admin-set hours."""
    return prescriptions_view(portal.prescriptions(patient_id, page.limit, page.offset))


@router.get("/patients/{patient_id}/reports")
def patient_reports(patient_id: int, portal: Portal, page: PageQuery):
    """Only while the patient shares data with this doctor, an admin allowed reports AND inside the hours."""
    return reports_view(portal.reports(patient_id, page.limit, page.offset))


@router.get("/patients/{patient_id}/reports/{report_id}/view")
def view_patient_report(patient_id: int, report_id: int, portal: Portal):
    report, content = portal.report_file(patient_id, report_id)
    name = report.original_filename
    disposition = f"inline; filename*=utf-8''{quote(name)}"
    if name.isascii() and '"' not in name:
        disposition = f"inline; filename=\"{name}\"; filename*=utf-8''{quote(name)}"
    return Response(
        content=content,
        media_type=report.file_type,
        headers={"Content-Disposition": disposition, "Cache-Control": "no-store"},
    )


@router.get("/colleagues")
def search_colleagues(portal: Portal, q: SearchTerm = None, specialty: SearchTerm = None):
    return doctors_view(portal.search_colleagues(q, specialty))


@router.post("/patients/{patient_id}/colleagues", status_code=status.HTTP_201_CREATED)
def add_colleague(patient_id: int, data: ColleagueAdd, portal: Portal):
    return grant_response("Colleague added to the case.", portal.add_colleague(patient_id, data.doctor_id))


@router.post("/patients/{patient_id}/referrals", status_code=status.HTTP_201_CREATED)
def refer_patient(patient_id: int, data: ReferralCreate, portal: Portal):
    return grant_response("Referral sent for the patient's approval.", portal.refer(patient_id, data))


@router.get("/referrals")
def referrals_sent(portal: Portal):
    return referrals_view(portal.referrals_sent())
