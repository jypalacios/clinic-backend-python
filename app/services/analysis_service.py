from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.analysis_schema import (
    AnalysisAssignment,
    AnalysisDetailCreate,
    AnalysisDetailUpdate,
    AnalysisGroupCreate,
    AnalysisGroupUpdate,
)


class AnalysisNotFoundError(LookupError):
    pass


class AnalysisService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AnalysisRepository(db)

    def list_types(self) -> list[dict]:
        return self.repo.list_types()

    def list_groups(self) -> list[dict]:
        return self.repo.list_groups()

    def list_details(self) -> list[dict]:
        return self.repo.list_details()

    def list_assignments(self, type_id: int, group_id: int | None = None) -> list[dict]:
        return self.repo.list_assignments(type_id, group_id)

    def create_detail(self, data: AnalysisDetailCreate, user_id: int, ip: str | None) -> int:
        try:
            detail_id = self.repo.create_detail_with_active(
                data.id_hc_general, data.detalle, data.activo, user_id, ip
            )
            self.repo.create(data.id_tipo_appointment, detail_id, user_id)
            self.db.commit()
            return detail_id
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("El tipo de cita o el grupo de historia clínica no existe.") from exc
            raise

    def create_group(self, data: AnalysisGroupCreate, user_id: int, ip: str | None) -> dict:
        try:
            group_id = self.repo.create_group(
                data.det_hcgeneral, data.id_espect, data.activo, user_id, ip
            )
            self.db.commit()
            group = self.repo.get_group(group_id)
            if group is None:
                raise AnalysisNotFoundError("El grupo de análisis no existe.")
            return group
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("La especialidad no existe.") from exc
            raise

    def update_group(self, group_id: int, data: AnalysisGroupUpdate, user_id: int, ip: str | None) -> dict:
        try:
            values = data.model_dump(exclude_unset=True)
            self.repo.update_group(
                group_id,
                values.get("det_hcgeneral"),
                values.get("id_espect"),
                values.get("activo"),
                user_id,
                ip,
            )
            self.db.commit()
            group = self.repo.get_group(group_id)
            if group is None:
                raise AnalysisNotFoundError("El grupo de análisis no existe.")
            return group
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("La especialidad no existe.") from exc
            raise

    def update_detail(self, detail_id: int, data: AnalysisDetailUpdate, user_id: int, ip: str | None) -> dict:
        try:
            values = data.model_dump(exclude_unset=True)
            self.repo.update_detail(
                detail_id,
                values.get("id_hc_general"),
                values.get("detalle"),
                values.get("activo"),
                user_id,
                ip,
            )
            self.db.commit()
            detail = self.repo.get_detail(detail_id)
            if detail is None:
                raise AnalysisNotFoundError("El detalle de análisis no existe.")
            return detail
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("El grupo de historia clínica no existe.") from exc
            raise

    def save(self, data: AnalysisAssignment, user_id: int, assignment_id: int | None = None) -> None:
        try:
            if assignment_id is None:
                self.repo.create(data.id_tipo_appointment, data.id_hc_detalle, user_id)
            else:
                self.repo.update(assignment_id, data.id_tipo_appointment, data.id_hc_detalle, user_id)
            self.db.commit()
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("El tipo de cita o el detalle de historia clínica no existe.") from exc
            if state == "P0002":
                raise AnalysisNotFoundError("La asociación no existe.") from exc
            raise
