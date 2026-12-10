from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.models.audit_log import AuditLog
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import LoginRequest, TokenResponse


class AuthService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)
        self.db = db

    def login(self, data: LoginRequest, ip: str | None = None) -> TokenResponse:
        user = self.repo.get_by_usuario(data.usuario)
        if not user:
            self._record_login_audit(None, data.usuario, "LOGIN_FAILED", ip)
            raise ValueError("Credenciales inválidas")

        if not verify_password(data.password, user.password):
            self._record_login_audit(user.id, data.usuario, "LOGIN_FAILED", ip)
            raise ValueError("Credenciales inválidas")

        token = create_access_token(subject=user.id, extra_claims={"auth_version": user.auth_version})
        self._record_login_audit(user.id, data.usuario, "LOGIN_SUCCESS", ip)
        return TokenResponse(access_token=token)

    def _record_login_audit(
        self,
        user_id: int | None,
        usuario: str,
        accion: str,
        ip: str | None,
    ) -> None:
        detalle = {"usuario": usuario}
        if accion == "LOGIN_FAILED":
            detalle["reason"] = "invalid_credentials"

        self.db.add(AuditLog(user_id=user_id, accion=accion, ip=ip, detalle=detalle))
        self.db.commit()
