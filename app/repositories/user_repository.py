from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_by_id_for_update(self, user_id: int) -> User | None:
        return self.db.query(User).filter(User.id == user_id).with_for_update().first()

    def get_by_email(self, email: str) -> User | None:
        return self.db.query(User).filter(func.lower(User.email) == email.lower()).first()

    def get_by_usuario(self, usuario: str) -> User | None:
        return self.db.query(User).filter(func.lower(User.usuario) == usuario.lower()).first()

    def get_by_usuario_for_update(self, usuario: str) -> User | None:
        return self.db.query(User).filter(func.lower(User.usuario) == usuario.lower()).with_for_update().first()

    def get_by_cedula(self, cedula: str) -> User | None:
        return self.db.query(User).filter(User.cedula == cedula).first()

    def list_all(self) -> list[User]:
        return self.db.query(User).all()

    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def update(self, user: User) -> User:
        self.db.commit()
        self.db.refresh(user)
        return user

    def delete(self, user: User) -> None:
        self.db.delete(user)
        self.db.commit()
