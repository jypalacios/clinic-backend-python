import asyncio
import json
import smtplib
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api.v1.auth import request_password_recovery, router
from app.core.deps import get_current_user
from app.core.security import create_access_token, get_password_hash, verify_password
from app.db.session import get_db
from app.schemas.auth_schema import PasswordRecoveryRequest
from app.schemas.user_schema import PasswordUpdate, UserUpdate
from app.services.password_recovery_service import (
    MAX_RECOVERY_ATTEMPTS,
    PasswordRecoveryService,
    RecoveryNotConfigured,
    send_temporary_password,
)
from app.services.user_service import UserService


class PasswordRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(
            id=3,
            email="ana@example.com",
            password=get_password_hash("password-original"),
            auth_version=0,
            recovery_password=None,
            recovery_expires_at=None,
            recovery_requested_at=None,
            recovery_attempts=0,
        )
        self.db = Mock()
        self.service = PasswordRecoveryService(self.db)
        self.service.repo = SimpleNamespace(
            db=self.db,
            get_by_usuario_for_update=Mock(return_value=self.user),
        )
        self.settings = SimpleNamespace(
            SMTP_HOST="smtp.example.com",
            SMTP_PORT=587,
            SMTP_USERNAME="",
            SMTP_PASSWORD="",
            SMTP_FROM="noreply@example.com",
            SMTP_USE_SSL=False,
        )

    def request_code(self):
        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings), \
             patch("app.services.password_recovery_service.secrets.token_urlsafe", return_value="codigo-temporal"), \
             patch("app.services.password_recovery_service.send_temporary_password") as send:
            self.service.request("ana")
        send.assert_called_once_with(self.settings, self.user.email, "codigo-temporal")

    def test_request_and_confirmation_replace_password_once_and_revoke_sessions(self):
        old_token = create_access_token(3, extra_claims={"auth_version": 0})
        self.request_code()
        self.assertTrue(verify_password("password-original", self.user.password))
        self.assertTrue(verify_password("codigo-temporal", self.user.recovery_password))
        self.assertEqual(self.user.recovery_expires_at - self.user.recovery_requested_at, timedelta(minutes=15))

        self.service.confirm("ana", "codigo-temporal", "nueva-contraseña")
        self.assertTrue(verify_password("nueva-contraseña", self.user.password))
        self.assertEqual(self.user.auth_version, 1)
        self.assertIsNone(self.user.recovery_password)
        with self.assertRaises(ValueError):
            self.service.confirm("ana", "codigo-temporal", "otra-contraseña")
        self.db.get.return_value = self.user
        with self.assertRaises(HTTPException) as raised:
            get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=old_token), self.db)
        self.assertEqual(raised.exception.status_code, 401)

    def test_expired_code_and_attempt_limit_do_not_change_password(self):
        self.request_code()
        self.user.recovery_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        with self.assertRaises(ValueError):
            self.service.confirm("ana", "codigo-temporal", "password-nuevo")
        self.user.recovery_expires_at = datetime.now(timezone.utc) + timedelta(minutes=1)
        for _ in range(MAX_RECOVERY_ATTEMPTS):
            with self.assertRaises(ValueError):
                self.service.confirm("ana", "incorrecta", "password-nuevo")
        with self.assertRaises(ValueError):
            self.service.confirm("ana", "codigo-temporal", "password-nuevo")
        self.assertTrue(verify_password("password-original", self.user.password))

    def test_mail_failure_preserves_existing_credentials_and_code(self):
        self.request_code()
        previous_hash = self.user.recovery_password
        self.user.recovery_requested_at -= timedelta(minutes=2)
        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings), \
             patch("app.services.password_recovery_service.send_temporary_password", side_effect=smtplib.SMTPException):
            with self.assertLogs("app.services.password_recovery_service", level="ERROR"):
                self.service.request("ana")
        self.assertEqual(self.user.recovery_password, previous_hash)
        self.assertTrue(verify_password("password-original", self.user.password))
        self.db.rollback.assert_called_once()

    def test_repeated_request_within_cooldown_does_not_send_another_email(self):
        self.request_code()
        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings), \
             patch("app.services.password_recovery_service.send_temporary_password") as send:
            self.service.request("ana")
        send.assert_not_called()

    def test_admin_password_and_email_changes_invalidate_outstanding_code(self):
        self.request_code()
        service = UserService(self.db)
        service.repo = SimpleNamespace(
            db=self.db,
            get_by_id_for_update=Mock(return_value=self.user),
            get_by_email=Mock(return_value=None),
            update=Mock(),
        )
        service.update_user(3, UserUpdate(email="other@example.com"), updated_by=1)
        self.assertIsNone(self.user.recovery_password)

        self.user.recovery_requested_at -= timedelta(minutes=2)
        self.request_code()
        service.update_password(3, PasswordUpdate(password="admin-password"), updated_by=1)
        self.assertIsNone(self.user.recovery_password)
        self.assertEqual(self.user.auth_version, 1)
        self.assertTrue(verify_password("admin-password", self.user.password))

    def test_unknown_user_has_same_response(self):
        self.service.repo.get_by_usuario_for_update.return_value = None
        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings), \
             patch("app.services.password_recovery_service.send_temporary_password") as send:
            self.service.request("desconocido")
        send.assert_not_called()
        with patch("app.api.v1.auth.PasswordRecoveryService") as service:
            response = request_password_recovery(PasswordRecoveryRequest(usuario="desconocido"), self.db)
        service.return_value.request.assert_called_once_with("desconocido")
        self.assertEqual(response, {"message": "Si el usuario existe, recibirá las instrucciones en su correo."})

    def test_missing_smtp_configuration_is_reported(self):
        self.settings.SMTP_HOST = ""
        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings):
            with self.assertLogs("app.services.password_recovery_service", level="ERROR"):
                with self.assertRaises(RecoveryNotConfigured):
                    self.service.request("ana")
        with patch("app.api.v1.auth.PasswordRecoveryService") as service:
            service.return_value.request.side_effect = RecoveryNotConfigured
            with self.assertRaises(HTTPException) as raised:
                request_password_recovery(PasswordRecoveryRequest(usuario="ana"), self.db)
        self.assertEqual(raised.exception.status_code, 503)

    def test_smtp_requires_tls_and_does_not_expose_password_in_subject(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        with patch("app.services.password_recovery_service.smtplib.SMTP", return_value=connection):
            send_temporary_password(self.settings, self.user.email, "codigo-temporal")
        connection.starttls.assert_called_once()
        message = connection.send_message.call_args.args[0]
        self.assertNotIn("codigo-temporal", message["Subject"])
        self.assertIn("codigo-temporal", message.get_content())

    def test_http_recovery_flow_requires_changing_password_before_login(self):
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides[get_db] = lambda: self.db

        def post(path, payload):
            async def call():
                body = json.dumps(payload).encode()
                sent = []
                received = False

                async def receive():
                    nonlocal received
                    if not received:
                        received = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    return {"type": "http.disconnect"}

                async def send(message):
                    sent.append(message)

                await app(
                    {
                        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                        "method": "POST", "scheme": "https", "path": path,
                        "raw_path": path.encode(), "query_string": b"", "root_path": "",
                        "headers": [(b"content-type", b"application/json")],
                        "server": ("test", 443), "client": ("test", 1234),
                    },
                    receive,
                    send,
                )
                return sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])

            return asyncio.run(call())

        with patch("app.services.password_recovery_service.get_settings", return_value=self.settings), \
             patch("app.services.password_recovery_service.secrets.token_urlsafe", return_value="codigo-temporal"), \
             patch("app.services.password_recovery_service.send_temporary_password"), \
             patch("app.repositories.user_repository.UserRepository.get_by_usuario_for_update", return_value=self.user), \
             patch("app.repositories.user_repository.UserRepository.get_by_usuario", return_value=self.user):
            status, _ = post("/api/v1/auth/password-recovery", {"usuario": "ana"})
            self.assertEqual(status, 200)
            status, _ = post("/api/v1/auth/login", {"usuario": "ana", "password": "codigo-temporal"})
            self.assertEqual(status, 401)
            status, body = post("/api/v1/auth/password-recovery/confirm", {
                "usuario": "ana", "temporary_password": "codigo-temporal", "new_password": "contraseña-nueva",
            })
            self.assertEqual((status, body), (204, b""))
            status, body = post("/api/v1/auth/login", {"usuario": "ana", "password": "contraseña-nueva"})
            self.assertEqual(status, 200)
            self.assertIn("access_token", json.loads(body))


if __name__ == "__main__":
    unittest.main()
