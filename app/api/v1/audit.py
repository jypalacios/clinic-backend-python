from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_permissions
from app.db.session import get_db
from app.schemas.audit_schema import AuditLogOut, JobLogOut
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    db: Session = Depends(get_db),
    _user=Depends(require_permissions("audit.view")),
):
    return AuditService(db).list_audit_logs()


@router.get("/jobs", response_model=list[JobLogOut])
def list_job_logs(
    db: Session = Depends(get_db),
    _user=Depends(require_permissions("audit.view")),
):
    return AuditService(db).list_job_logs()
