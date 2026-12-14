import logging

<<<<<<< HEAD
from fastapi import APIRouter, Depends, HTTPException, Request, status
=======
from fastapi import APIRouter, Depends, HTTPException, status
>>>>>>> origin/main
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.turnstile import require_turnstile
from app.db.session import get_db
from app.schemas.auth_schema import LoginRequest, PasswordRecoveryConfirm, PasswordRecoveryRequest, TokenResponse
from app.services.auth_service import AuthService
from app.services.password_recovery_service import PasswordRecoveryService, RecoveryNotConfigured

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/password-recovery", dependencies=[Depends(require_turnstile)])
def request_password_recovery(data: PasswordRecoveryRequest, db: Session = Depends(get_db)):
    try:
        PasswordRecoveryService(db).request(data.usuario.strip())
    except RecoveryNotConfigured as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La recuperación de contraseña no está disponible.",
        ) from exc
    return {"message": "Si el usuario existe, recibirá las instrucciones en su correo."}


@router.post(
    "/password-recovery/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_turnstile)],
)
def confirm_password_recovery(data: PasswordRecoveryConfirm, db: Session = Depends(get_db)):
    try:
        PasswordRecoveryService(db).confirm(data.usuario.strip(), data.temporary_password, data.new_password)
    except ValueError as exc:
        # El motivo real se registra en el servidor; al cliente se le devuelve un mensaje
        # genérico para no revelar si el usuario existe ni qué dato falló.
        logger.info("Confirmación de recuperación fallida: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo restablecer la contraseña. Verifique los datos o solicite un nuevo código.",
        ) from exc


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(require_turnstile)])
<<<<<<< HEAD
def login(
    data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
=======
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
>>>>>>> origin/main
    service = AuthService(db)
    try:
        return service.login(data, ip=request.client.host if request.client else None)
    except ValueError as exc:
        # Mensaje genérico: evita enumerar usuarios. El detalle queda en el log.
        logger.info("Login fallido: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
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
