from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    password: str


class PasswordRecoveryRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)


class PasswordRecoveryConfirm(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    temporary_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str
    exp: int | None = None
