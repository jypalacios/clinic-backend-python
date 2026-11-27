import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.auth import login
from app.core.security import decode_access_token, get_password_hash
from app.schemas.auth_schema import LoginRequest


class AuthLoginTests(unittest.TestCase):
    def test_login_accepts_username_and_password(self):
        user = SimpleNamespace(id=12, password=get_password_hash("password123"), auth_version=0)
        with patch("app.services.auth_service.UserRepository") as repository:
            repository.return_value.get_by_usuario.return_value = user

            response = login(LoginRequest(usuario="Ana", password="password123"), Mock())

        repository.return_value.get_by_usuario.assert_called_once_with("Ana")
        self.assertEqual(decode_access_token(response.access_token)["sub"], "12")

    def test_invalid_username_or_password_returns_unauthorized(self):
        user = SimpleNamespace(id=12, password=get_password_hash("password123"))
        for found_user in (None, user):
            with self.subTest(found_user=found_user):
                with patch("app.services.auth_service.UserRepository") as repository:
                    repository.return_value.get_by_usuario.return_value = found_user
                    with self.assertRaises(HTTPException) as raised:
                        login(LoginRequest(usuario="ana", password="incorrecta"), Mock())
                self.assertEqual(raised.exception.status_code, 401)
                self.assertEqual(raised.exception.detail, "Credenciales inválidas")

    def test_email_alone_is_not_a_login_identifier(self):
        with self.assertRaises(ValidationError):
            LoginRequest(email="ana@example.com", password="password123")


if __name__ == "__main__":
    unittest.main()
