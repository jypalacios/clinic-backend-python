import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.auth import login
from app.core.security import decode_access_token, get_password_hash
from app.schemas.auth_schema import LoginRequest


class AuthLoginTests(unittest.TestCase):
    def setUp(self):
        self.request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

    def test_login_accepts_username_and_password(self):
        user = SimpleNamespace(id=12, password=get_password_hash("password123"), auth_version=0)
        db = Mock()
        with patch("app.services.auth_service.UserRepository") as repository:
            repository.return_value.get_by_usuario.return_value = user

            response = login(LoginRequest(usuario="Ana", password="password123"), self.request, db)

        repository.return_value.get_by_usuario.assert_called_once_with("Ana")
        self.assertEqual(decode_access_token(response.access_token)["sub"], "12")
        audit = db.add.call_args.args[0]
        self.assertEqual(audit.user_id, 12)
        self.assertEqual(audit.accion, "LOGIN_SUCCESS")
        self.assertEqual(audit.ip, "127.0.0.1")
        self.assertEqual(audit.detalle, {"usuario": "Ana"})
        db.commit.assert_called_once_with()

    def test_invalid_username_or_password_returns_unauthorized(self):
        user = SimpleNamespace(id=12, password=get_password_hash("password123"))
        for found_user in (None, user):
            with self.subTest(found_user=found_user):
                db = Mock()
                with patch("app.services.auth_service.UserRepository") as repository:
                    repository.return_value.get_by_usuario.return_value = found_user
                    with self.assertRaises(HTTPException) as raised:
                        login(LoginRequest(usuario="ana", password="incorrecta"), self.request, db)
                self.assertEqual(raised.exception.status_code, 401)
                self.assertEqual(raised.exception.detail, "Usuario o contraseña incorrectos")
                audit = db.add.call_args.args[0]
                self.assertEqual(audit.user_id, None if found_user is None else 12)
                self.assertEqual(audit.accion, "LOGIN_FAILED")
                self.assertEqual(audit.ip, "127.0.0.1")
                self.assertEqual(
                    audit.detalle,
                    {"usuario": "ana", "reason": "invalid_credentials"},
                )
                db.commit.assert_called_once_with()

    def test_email_alone_is_not_a_login_identifier(self):
        with self.assertRaises(ValidationError):
            LoginRequest(email="ana@example.com", password="password123")


if __name__ == "__main__":
    unittest.main()
