from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.clinical_record_repository import ClinicalRecordRepository
from app.schemas.analysis_schema import AnalysisAssignment, AnalysisDetailCreate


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
        return ClinicalRecordRepository(self.db).list_measure_types()

    def list_assignments(self, type_id: int, group_id: int | None = None) -> list[dict]:
        return self.repo.list_assignments(type_id, group_id)

    def create_detail(self, data: AnalysisDetailCreate, user_id: int, ip: str | None) -> int:
        try:
            detail_id = self.repo.create_detail(data.id_hc_general, data.detalle, user_id, ip)
            self.repo.create(data.id_tipo_appointment, detail_id, user_id)
            self.db.commit()
            return detail_id
        except DBAPIError as exc:
            self.db.rollback()
            state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            if state == "23503":
                raise ValueError("El tipo de cita o el grupo de historia clínica no existe.") from exc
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
