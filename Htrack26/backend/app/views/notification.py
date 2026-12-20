"""Response shapes for notifications."""

from datetime import datetime

from app.entities import Notification
from app.views.response import ViewModel, render_many, success


class NotificationView(ViewModel):
    id: int
    kind: str
    title: str
    message: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


def notifications_view(items: list[Notification], unread: int) -> dict:
    return success(unread=unread, notifications=render_many(NotificationView, items))
