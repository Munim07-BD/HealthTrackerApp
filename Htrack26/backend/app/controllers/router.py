"""Mounts every controller under the /api prefix."""

from fastapi import APIRouter

from app.controllers import (
    auth_controller,
    consultation_controller,
    diagnostic_controller,
    health_controller,
    patient_controller,
    prescription_controller,
    report_controller,
)

api_router = APIRouter(prefix="/api")

for controller in (
    health_controller,
    auth_controller,
    diagnostic_controller,
    patient_controller,
    consultation_controller,
    prescription_controller,
    report_controller,
):
    api_router.include_router(controller.router)
