"""Notifications for the logged-in patient (/auth/...) and doctor (/doctor/...)."""

from fastapi import APIRouter, Query

from app.controllers.deps import CurrentDoctorUser, CurrentUser, service
from app.services.notification_service import NotificationService
from app.views.notification import NotificationView, notifications_view
from app.views.response import render, success

router = APIRouter(tags=["Notifications"])

Limit = Query(default=50, ge=1, le=100)


# --- patient ----------------------------------------------------------------------

@router.get("/auth/notifications")
def patient_notifications(current: CurrentUser, limit: int = Limit,
                          notes: NotificationService = service(NotificationService)):
    return notifications_view(notes.list(patient_id=current.patient_id, limit=limit),
                              notes.unread_count(patient_id=current.patient_id))


@router.post("/auth/notifications/read-all")
def patient_read_all(current: CurrentUser, notes: NotificationService = service(NotificationService)):
    return success("All notifications marked as read.", changed=notes.mark_all_read(patient_id=current.patient_id))


@router.post("/auth/notifications/{notification_id}/read")
def patient_read(notification_id: int, current: CurrentUser,
                 notes: NotificationService = service(NotificationService)):
    return success(notification=render(NotificationView, notes.mark_read(notification_id, patient_id=current.patient_id)))


@router.get("/doctor/notifications")
def doctor_notifications(current: CurrentDoctorUser, limit: int = Limit,
                         notes: NotificationService = service(NotificationService)):
    return notifications_view(notes.list(doctor_id=current.doctor_id, limit=limit),
                              notes.unread_count(doctor_id=current.doctor_id))


@router.post("/doctor/notifications/read-all")
def doctor_read_all(current: CurrentDoctorUser, notes: NotificationService = service(NotificationService)):
    return success("All notifications marked as read.", changed=notes.mark_all_read(doctor_id=current.doctor_id))


@router.post("/doctor/notifications/{notification_id}/read")
def doctor_read(notification_id: int, current: CurrentDoctorUser,
                notes: NotificationService = service(NotificationService)):
    return success(notification=render(NotificationView, notes.mark_read(notification_id, doctor_id=current.doctor_id)))
