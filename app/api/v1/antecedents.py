from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.core.deps import require_permissions
from app.db.session import get_db
from app.models.user import User
from app.repositories.antecedent_repository import AntecedentRepository
from app.schemas.antecedent_schema import (
    AntecedentInput,
    AntecedentOut,
    AntecedentSpecialtyOut,
    SubAntecedentInput,
    SubAntecedentLevel1Input,
    SubAntecedentLevel1Out,
    SubAntecedentOut,
)
from app.services.antecedent_service import AntecedentNotFoundError, AntecedentService

router = APIRouter(prefix="/antecedents", tags=["antecedents"])


@router.get("", response_model=list[AntecedentOut])
def list_antecedents(db: Session = Depends(get_db), _user: User = Depends(require_permissions("antecedents.view"))):
    return AntecedentRepository(db).list_antecedents()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_antecedent(
    data: AntecedentInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("antecedents.manage")),
):
    try:
        AntecedentService(db).save_antecedent(data, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Antecedente creado correctamente."}


@router.put("/{antecedent_id}")
def update_antecedent(
    data: AntecedentInput,
    antecedent_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("antecedents.manage")),
):
    try:
        AntecedentService(db).save_antecedent(data, user.id, antecedent_id)
    except AntecedentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Antecedente actualizado correctamente."}


@router.get("/specialties", response_model=list[AntecedentSpecialtyOut])
def list_specialties(db: Session = Depends(get_db), _user: User = Depends(require_permissions("antecedents.view"))):
    return AntecedentRepository(db).list_specialties()


@router.get("/items", response_model=list[SubAntecedentOut])
def list_items(db: Session = Depends(get_db), _user: User = Depends(require_permissions("antecedents.view"))):
    return AntecedentRepository(db).list_sub_antecedents()


@router.get("/level1", response_model=list[SubAntecedentLevel1Out])
def list_items_level1(db: Session = Depends(get_db), _user: User = Depends(require_permissions("antecedents.view"))):
    return AntecedentRepository(db).list_sub_antecedents_level1()


@router.post("/level1", status_code=status.HTTP_201_CREATED)
def create_item_level1(
    data: SubAntecedentLevel1Input,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("antecedents.manage")),
):
    try:
        AntecedentService(db).save_sub_antecedent_level1(data, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Subantecedente nivel 1 creado correctamente."}


@router.put("/level1/{item_id}")
def update_item_level1(
    data: SubAntecedentLevel1Input,
    item_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("antecedents.manage")),
):
    try:
        AntecedentService(db).save_sub_antecedent_level1(data, user.id, item_id)
    except AntecedentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Subantecedente nivel 1 actualizado correctamente."}


@router.post("/items", status_code=status.HTTP_201_CREATED)
def create_item(data: SubAntecedentInput, db: Session = Depends(get_db), user: User = Depends(require_permissions("antecedents.manage"))):
    try:
        AntecedentService(db).save(data, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Subantecedente creado correctamente."}


@router.put("/items/{item_id}")
def update_item(data: SubAntecedentInput, item_id: int = Path(gt=0), db: Session = Depends(get_db), user: User = Depends(require_permissions("antecedents.manage"))):
    try:
        AntecedentService(db).save(data, user.id, item_id)
    except AntecedentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Subantecedente actualizado correctamente."}
