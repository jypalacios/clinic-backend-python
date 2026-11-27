from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import LoginRequest, TokenResponse


class AuthService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def login(self, data: LoginRequest) -> TokenResponse:
        user = self.repo.get_by_usuario(data.usuario)
        if not user:
            raise ValueError("Credenciales inválidas")

        if not verify_password(data.password, user.password):
            raise ValueError("Credenciales inválidas")

        token = create_access_token(subject=user.id, extra_claims={"auth_version": user.auth_version})
        return TokenResponse(access_token=token)
