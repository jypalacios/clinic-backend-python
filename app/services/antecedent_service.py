from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.antecedent_repository import AntecedentRepository
from app.schemas.antecedent_schema import (
    AntecedentInput,
    SubAntecedentInput,
    SubAntecedentLevel1Input,
)


class AntecedentNotFoundError(LookupError):
    pass


class AntecedentService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AntecedentRepository(db)

    def save_antecedent(
        self,
        data: AntecedentInput,
        user_id: int,
        item_id: int | None = None,
    ) -> None:
        self._save(
            lambda: self.repo.save_antecedent(data, user_id, item_id),
            lambda: self.repo.lock_antecedent(item_id) if item_id is not None else True,
            "El antecedente no existe.",
        )

    def save(self, data: SubAntecedentInput, user_id: int, item_id: int | None = None) -> None:
        self._save(
            lambda: self.repo.save(data, user_id, item_id),
            lambda: self.repo.lock_sub_antecedent(item_id) if item_id is not None else True,
            "El subantecedente no existe.",
        )

    def save_sub_antecedent_level1(
        self,
        data: SubAntecedentLevel1Input,
        user_id: int,
        item_id: int | None = None,
    ) -> None:
        self._save(
            lambda: self.repo.save_sub_antecedent_level1(data, user_id, item_id),
            lambda: self.repo.lock_sub_antecedent_level1(item_id) if item_id is not None else True,
            "El subantecedente nivel 1 no existe.",
        )

    def _save(self, operation, lock, not_found_message: str) -> None:
        try:
            if not lock():
                raise AntecedentNotFoundError(not_found_message)
            operation()
            self.db.commit()
        except AntecedentNotFoundError:
            self.db.rollback()
            raise
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("El antecedente o la especialidad no existe.") from exc
            raise
