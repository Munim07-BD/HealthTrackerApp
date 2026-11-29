"""Response envelope helpers shared by every view."""

from collections.abc import Iterable
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.repositories.base import Page


class ViewModel(BaseModel):
    """Base for response shapes; reads attributes straight from ORM entities."""

    model_config = ConfigDict(from_attributes=True)


def render(view: type[ViewModel], obj: Any, **dump_options: Any) -> dict:
    return view.model_validate(obj).model_dump(mode="json", **dump_options)


def render_many(view: type[ViewModel], objs: Iterable[Any]) -> list[dict]:
    return [render(view, obj) for obj in objs]


def success(message: str | None = None, **data: Any) -> dict:
    body: dict[str, Any] = {"status": "success"}
    if message:
        body["message"] = message
    return body | data


def paginated(
    key: str,
    page: Page,
    view: type[ViewModel],
    *,
    total_key: str | None = None,
    **extra: Any,
) -> dict:
    """``{"status", **extra, "total_<key>", "limit", "offset", "<key>": [...]}``"""
    return success(
        **extra,
        **{
            total_key or f"total_{key}": page.total,
            "limit": page.limit,
            "offset": page.offset,
            key: render_many(view, page.items),
        },
    )
