from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.schemas.auth_schema import LoginRequest, PasswordRecoveryConfirm, PasswordRecoveryRequest, TokenResponse
from app.services.auth_service import AuthService
from app.services.password_recovery_service import PasswordRecoveryService, RecoveryNotConfigured

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/password-recovery")
def request_password_recovery(data: PasswordRecoveryRequest, db: Session = Depends(get_db)):
    try:
        PasswordRecoveryService(db).request(data.usuario.strip())
    except RecoveryNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La recuperación de contraseña no está disponible.",
        ) from exc
    return {"message": "Si el usuario existe, recibirá las instrucciones en su correo."}


@router.post("/password-recovery/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_password_recovery(data: PasswordRecoveryConfirm, db: Session = Depends(get_db)):
    try:
        PasswordRecoveryService(db).confirm(data.usuario.strip(), data.temporary_password, data.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    service = AuthService(db)
    try:
        return service.login(data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


@router.get("/me")
def get_me(current_user=Depends(get_current_user)):
    return {
        "id": current_user.id,
        "nombre": current_user.nombre,
        "apellido": current_user.apellido,
        "usuario": current_user.usuario,
        "email": current_user.email,
        "role": current_user.role.nom_role if current_user.role else None,
        "id_role": current_user.id_role,
        "permissions": current_user.role.permisos if current_user.role else [],
    }
