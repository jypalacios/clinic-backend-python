from sqlalchemy.orm import Session

from app.repositories.audit_repository import AuditRepository


class AuditService:
    def __init__(self, db: Session):
        self.repo = AuditRepository(db)

    def list_audit_logs(self) -> list[dict]:
        return self.repo.list_audit_logs()

    def list_job_logs(self) -> list[dict]:
        return self.repo.list_job_logs()
