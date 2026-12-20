"""In-app notifications: trend alerts and sharing/referral updates for patients and doctors.

``notify_patient`` / ``notify_doctor`` only stage a row; it is committed with
the change that caused it, so a notification never exists without its cause.
"""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import ensure_found
from app.core.security import utc_now
from app.entities import Notification
from app.entities.notification import KIND_TREND_ALERT
from app.services.trend_analysis import FALLING, OUT_OF_RANGE, RISING, SUDDEN_CHANGE, TrendResult

TREND_WORDING = {
    RISING: "a possible rising trend",
    FALLING: "a possible falling trend",
    SUDDEN_CHANGE: "a possible sudden change",
    OUT_OF_RANGE: "a possible out-of-range value",
}
# Alerts describe a possible trend and point to a doctor; they never diagnose.
NOT_A_DIAGNOSIS = "This is not a diagnosis. Please consult a doctor."


def trend_alert_text(test_name: str, trend: TrendResult, specialty: str) -> tuple[str, str]:
    wording = TREND_WORDING.get(trend.label, "a possible change")
    title = f"Possible trend in {test_name}"
    message = (
        f"Your saved {test_name} results show {wording}. {NOT_A_DIAGNOSIS} "
        f"Suggested specialty: {specialty}."
    )
    return title, message


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    # --- creating (staged, committed by the caller) --------------------------------

    def notify_patient(self, patient_id: int, kind: str, title: str, message: str, link: str | None = None) -> None:
        self.db.add(Notification(patient_id=patient_id, kind=kind, title=title[:150], message=message[:500], link=link))

    def notify_doctor(self, doctor_id: int, kind: str, title: str, message: str, link: str | None = None) -> None:
        self.db.add(Notification(doctor_id=doctor_id, kind=kind, title=title[:150], message=message[:500], link=link))

    def trend_alert(self, patient_id: int, test_name: str, trend: TrendResult, specialty: str) -> None:
        title, message = trend_alert_text(test_name, trend, specialty)
        # Don't repeat an identical alert the patient hasn't read yet; a changed trend still notifies.
        already_unread = self.db.scalar(
            select(Notification.id).where(
                Notification.patient_id == patient_id,
                Notification.kind == KIND_TREND_ALERT,
                Notification.title == title[:150],
                Notification.message == message[:500],
                Notification.read_at.is_(None),
            ).limit(1)
        )
        if already_unread is None:
            self.notify_patient(patient_id, KIND_TREND_ALERT, title, message, "/trends")

    # --- reading ------------------------------------------------------------------

    @staticmethod
    def _owner(patient_id: int | None, doctor_id: int | None):
        return Notification.patient_id == patient_id if patient_id is not None else Notification.doctor_id == doctor_id

    def list(self, *, patient_id: int | None = None, doctor_id: int | None = None, limit: int = 50) -> list[Notification]:
        return list(
            self.db.scalars(
                select(Notification)
                .where(self._owner(patient_id, doctor_id))
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .limit(limit)
            )
        )

    def unread_count(self, *, patient_id: int | None = None, doctor_id: int | None = None) -> int:
        return self.db.scalar(
            select(func.count()).select_from(Notification).where(
                self._owner(patient_id, doctor_id), Notification.read_at.is_(None)
            )
        ) or 0

    def mark_read(self, notification_id: int, *, patient_id: int | None = None, doctor_id: int | None = None) -> Notification:
        notification = ensure_found(
            self.db.scalar(
                select(Notification).where(Notification.id == notification_id, self._owner(patient_id, doctor_id))
            ),
            "Notification not found.",
        )
        if notification.read_at is None:
            notification.read_at = utc_now()
            self.db.commit()
        return notification

    def mark_all_read(self, *, patient_id: int | None = None, doctor_id: int | None = None) -> int:
        changed = self.db.execute(
            update(Notification)
            .where(self._owner(patient_id, doctor_id), Notification.read_at.is_(None))
            .values(read_at=utc_now())
        ).rowcount
        self.db.commit()
        return changed
