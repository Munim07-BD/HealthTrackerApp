"""Mounts every controller under the /api prefix."""

from fastapi import APIRouter

from app.controllers import (
    account_controller,
    admin_auth_controller,
    admin_controller,
    auth_controller,
    consultation_controller,
    diagnostic_controller,
    doctor_auth_controller,
    doctor_portal_controller,
    health_controller,
    notification_controller,
    patient_controller,
    medicine_controller,
    prescription_controller,
    report_controller,
    sharing_controller,
)

api_router = APIRouter(prefix="/api")

for controller in (
    health_controller,
    auth_controller,
    account_controller,
    diagnostic_controller,
    sharing_controller,
    doctor_auth_controller,
    doctor_portal_controller,
    admin_auth_controller,
    admin_controller,
    notification_controller,
    patient_controller,
    consultation_controller,
    medicine_controller,
    prescription_controller,
    report_controller,
):
    api_router.include_router(controller.router)
