"""Generic repository: shared CRUD + pagination so concrete repositories stay tiny."""

from dataclasses import dataclass
from typing import Any, ClassVar, Generic, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.base import Base

EntityT = TypeVar("EntityT", bound=Base)


@dataclass(frozen=True)
class Page(Generic[EntityT]):
    items: list[EntityT]
    total: int
    limit: int
    offset: int


class BaseRepository(Generic[EntityT]):
    entity: ClassVar[type[Base]]
    # Ordering used by the patient-scoped list helpers.
    default_order: ClassVar[tuple[Any, ...]] = ()

    def __init__(self, db: Session):
        self.db = db

    # --- basic CRUD ---------------------------------------------------------

    def get(self, entity_id: int) -> EntityT | None:
        return self.db.get(self.entity, entity_id)

    def add(self, obj: EntityT) -> EntityT:
        """Stage an entity and flush so database defaults (like id) are populated."""
        self.db.add(obj)
        self.db.flush()
        return obj

    def save(self, obj: EntityT) -> EntityT:
        """Insert/update a single entity and commit."""
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    # --- queries ------------------------------------------------------------

    def paginate(self, stmt: Select, limit: int, offset: int) -> Page[EntityT]:
        total = self.db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        items = list(self.db.scalars(stmt.limit(limit).offset(offset)))
        return Page(items=items, total=total or 0, limit=limit, offset=offset)

    def _by_patient(self, patient_id: int) -> Select:
        return (
            select(self.entity)
            .where(self.entity.patient_id == patient_id)
            .order_by(*self.default_order)
        )

    def page_by_patient(self, patient_id: int, limit: int, offset: int) -> Page[EntityT]:
        return self.paginate(self._by_patient(patient_id), limit, offset)

    def all_by_patient(self, patient_id: int) -> list[EntityT]:
        return list(self.db.scalars(self._by_patient(patient_id)))

    def get_for_patient(self, entity_id: int, patient_id: int) -> EntityT | None:
        return self.db.scalar(
            select(self.entity).where(
                self.entity.id == entity_id,
                self.entity.patient_id == patient_id,
            )
        )
