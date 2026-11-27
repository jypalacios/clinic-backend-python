from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import require_any_permission, require_permissions, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.clinical_record_schema import (
    ClinicalEntryCreate,
    ClinicalRecordCreate,
    ClinicalRecordOut,
    ClinicalRevisionSystemTypeOut,
)
from app.services.clinical_record_service import ClinicalRecordService

router = APIRouter(prefix="/clinical-records", tags=["clinical-records"])


@router.get("/patients/{patient_id}/has-entries")
def patient_has_clinical_entries(
    patient_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_permissions("appointments.manage")),
):
    return {"has_entries": ClinicalRecordService(db).patient_has_entries(patient_id)}


@router.get("/", response_model=list[ClinicalRecordOut])
def list_clinical_records(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.view", "consultations.view")
    ),
):
    return ClinicalRecordService(db).list_records(current_user)


@router.get("/cups")
def list_consultation_cups(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    _current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create", "consultations.edit")
    ),
):
    return ClinicalRecordService(db).list_cups(q, limit)


@router.get("/diagnoses")
def list_consultation_diagnoses(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    _current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create", "consultations.edit")
    ),
):
    return ClinicalRecordService(db).list_diagnoses(q, limit)


@router.get("/measure-types")
def list_measure_types(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create", "consultations.edit")
    ),
):
    return ClinicalRecordService(db).list_measure_types(current_user)

@router.get("/measure-config")
def get_measure_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create", "consultations.edit")
    ),
    appointment_id: int | None = Query(default=None, gt=0),
):
    return ClinicalRecordService(db).measure_config(current_user, appointment_id)


@router.get("/revision-sistemas", response_model=list[ClinicalRevisionSystemTypeOut])
def list_revision_system_types(
    db: Session = Depends(get_db),
    _current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create", "consultations.edit")
    ),
):
    return ClinicalRecordService(db).list_revision_system_types()


@router.get("/appointments/{appointment_id}/antecedents")
def list_appointment_antecedents(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.view", "consultations.view")
    ),
):
    return ClinicalRecordService(db).appointment_antecedents(appointment_id, current_user)


@router.get("/patients/{patient_id}/cups")
def list_patient_cups(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.view", "consultations.view")
    ),
):
    return ClinicalRecordService(db).list_patient_cups(patient_id, current_user)


@router.post("/", response_model=ClinicalRecordOut, status_code=status.HTTP_201_CREATED)
def create_clinical_record(
    data: ClinicalRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create")
    ),
):
    try:
        return ClinicalRecordService(db).create_record(data, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put(
    "/{record_id}/entries/{entry_id}",
    response_model=ClinicalRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def correct_clinical_entry(
    record_id: int,
    entry_id: int,
    data: ClinicalEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.edit")
    ),
):
    try:
        return ClinicalRecordService(db).append_entry(record_id, data, entry_id, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/{record_id}/entries",
    response_model=ClinicalRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def add_clinical_entry(
    record_id: int,
    data: ClinicalEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_any_permission("medical_history.manage", "consultations.create")
    ),
):
    try:
        return ClinicalRecordService(db).append_entry(record_id, data, None, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete(
    "/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin"))],
)
def archive_clinical_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("medical_history.delete")),
):
    try:
        ClinicalRecordService(db).archive_record(record_id, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{record_id}/restore",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin"))],
)
def restore_clinical_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("medical_history.delete")),
):
    try:
        ClinicalRecordService(db).restore_record(record_id, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
