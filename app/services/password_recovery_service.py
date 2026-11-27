import logging
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_password_hash, verify_password
from app.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

RECOVERY_LIFETIME = timedelta(minutes=15)
RECOVERY_COOLDOWN = timedelta(minutes=1)
MAX_RECOVERY_ATTEMPTS = 5


class RecoveryNotConfigured(Exception):
    pass


def send_temporary_password(settings: Settings, email: str, password: str) -> None:
    message = EmailMessage()
    message["Subject"] = "Recuperación de contraseña"
    message["From"] = settings.SMTP_FROM
    message["To"] = email
    message.set_content(
        "Se solicitó recuperar la contraseña de su cuenta.\n\n"
        f"Contraseña temporal: {password}\n\n"
        "Es válida por 15 minutos y solo sirve para establecer una nueva contraseña. "
        "Si no solicitó este cambio, ignore este mensaje y no comparta la contraseña temporal."
    )
    context = ssl.create_default_context()
    if settings.SMTP_USE_SSL:
        connection = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10, context=context)
    else:
        connection = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
    with connection:
        if not settings.SMTP_USE_SSL:
            connection.starttls(context=context)
        if settings.SMTP_USERNAME:
            connection.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        connection.send_message(message)


class PasswordRecoveryService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def request(self, usuario: str) -> None:
        settings = get_settings()
        if (
            not settings.SMTP_HOST
            or not settings.SMTP_FROM
            or bool(settings.SMTP_USERNAME) != bool(settings.SMTP_PASSWORD)
        ):
            logger.error("La recuperación de contraseña no tiene SMTP configurado")
            raise RecoveryNotConfigured

        user = self.repo.get_by_usuario_for_update(usuario)
        now = datetime.now(timezone.utc)
        if not user or (
            user.recovery_requested_at
            and now - user.recovery_requested_at < RECOVERY_COOLDOWN
        ):
            return

        temporary_password = secrets.token_urlsafe(18)
        password_hash = get_password_hash(temporary_password)
        try:
            send_temporary_password(settings, user.email, temporary_password)
        except (smtplib.SMTPException, OSError) as exc:
            self.repo.db.rollback()
            logger.error("No se pudo enviar el correo de recuperación (%s)", type(exc).__name__)
            return

        now = datetime.now(timezone.utc)
        user.recovery_password = password_hash
        user.recovery_expires_at = now + RECOVERY_LIFETIME
        user.recovery_requested_at = now
        user.recovery_attempts = 0
        self.repo.db.commit()

    def confirm(self, usuario: str, temporary_password: str, new_password: str) -> None:
        user = self.repo.get_by_usuario_for_update(usuario)
        now = datetime.now(timezone.utc)
        if (
            not user
            or not user.recovery_password
            or not user.recovery_expires_at
            or user.recovery_expires_at <= now
            or user.recovery_attempts >= MAX_RECOVERY_ATTEMPTS
        ):
            raise ValueError("La contraseña temporal es inválida o ha expirado")

        if not verify_password(temporary_password, user.recovery_password):
            user.recovery_attempts += 1
            self.repo.db.commit()
            raise ValueError("La contraseña temporal es inválida o ha expirado")

        if temporary_password == new_password:
            raise ValueError("La nueva contraseña debe ser diferente de la temporal")

        user.password = get_password_hash(new_password)
        user.auth_version += 1
        user.recovery_password = None
        user.recovery_expires_at = None
        user.recovery_attempts = 0
        user.fec_actualizacion = now
        user.usu_actualizacion = user.id
        self.repo.db.commit()
