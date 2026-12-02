"""
Configuración de la aplicación.
Todos los valores sensibles / dependientes del entorno se leen de variables
de entorno (inyectadas por docker-compose / .env). Nada queda hardcodeado.

Fuera de desarrollo (APP_ENV != "development") la aplicación se niega a
arrancar si la configuración de seguridad es insegura.
"""
from functools import lru_cache
from typing import Literal
from urllib.parse import quote_plus

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Valores que nunca deben usarse como secreto JWT fuera de desarrollo.
INSECURE_JWT_SECRETS = {"changeme-in-env", "changeme", "secret", "secret_key"}

# Claves secretas de prueba de Cloudflare Turnstile: aceptan cualquier token.
TURNSTILE_TEST_SECRETS = {
    "1x0000000000000000000000000000000AA",
    "2x0000000000000000000000000000000AA",
    "3x0000000000000000000000000000000AA",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # --- Conexión a PostgreSQL (obligatorio: .env) --------------------
    POSTGRES_HOST: str
    POSTGRES_PORT: int
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    DB_POOL_SIZE: int
    DB_MAX_OVERFLOW: int
    DB_ECHO: bool

    @property
    def DATABASE_URL(self) -> str:
        user = quote_plus(self.POSTGRES_USER)
        password = quote_plus(self.POSTGRES_PASSWORD)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # --- Seguridad / JWT ----------------------------------------------
    # El valor por defecto solo es válido en desarrollo (ver validar_entorno).
    JWT_SECRET: str = Field(
        default="changeme-in-env",
        validation_alias=AliasChoices("JWT_SECRET", "SECRET_KEY"),
    )
    JWT_ALGORITHM: str = Field(
        default="HS256",
        validation_alias=AliasChoices("JWT_ALGORITHM", "ALGORITHM"),
    )
    JWT_EXPIRE_MINUTES: int = Field(
        default=30,
        validation_alias=AliasChoices(
            "JWT_EXPIRE_MINUTES",
            "ACCESS_TOKEN_EXPIRE_MINUTES",
        ),
    )

    # --- Cloudflare Turnstile (captcha) --------------------------------
    TURNSTILE_ENABLED: bool = True
    TURNSTILE_SECRET: str = ""
    TURNSTILE_ALLOWED_HOSTS: str = ""  # hostnames separados por coma

    @property
    def turnstile_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.TURNSTILE_ALLOWED_HOSTS.split(",") if h.strip()]

    # --- Correo para recuperación de contraseña -----------------------
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_SSL: bool = False

    # --- Aplicación ---------------------------------------------------
    PROJECT_NAME: str = "ClinicaApp"
    APP_VERSION: str = "1.0.0"
    # El valor por defecto es el más estricto: un .env sin APP_ENV se trata como producción.
    APP_ENV: Literal["development", "staging", "production"] = "production"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost"  # separados por coma

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    # --- Repositorio (metadatos / trazabilidad de despliegue) ---------
    GITHUB_REPO_URL: str = ""
    GITHUB_BRANCH: str = "main"

    # --- Validaciones de seguridad ------------------------------------
    @model_validator(mode="after")
    def validar_entorno(self) -> "Settings":
        errores: list[str] = []

        # En todos los ambientes
        if self.JWT_ALGORITHM.strip().lower() == "none":
            errores.append("JWT_ALGORITHM no puede ser 'none'")
        if self.TURNSTILE_ENABLED and not self.TURNSTILE_SECRET:
            errores.append("TURNSTILE_SECRET es obligatorio si TURNSTILE_ENABLED=true")

        # Solo fuera de desarrollo (staging y producción)
        if self.APP_ENV != "development":
            if self.JWT_SECRET in INSECURE_JWT_SECRETS or len(self.JWT_SECRET) < 32:
                errores.append(
                    "JWT_SECRET inseguro: use al menos 32 caracteres y no el valor por defecto"
                )
            if "*" in self.cors_origins_list:
                errores.append("CORS_ORIGINS no puede contener '*'")
            if self.DB_ECHO:
                errores.append("DB_ECHO debe ser false (el SQL con datos clínicos iría a los logs)")
            if not self.TURNSTILE_ENABLED:
                errores.append("TURNSTILE_ENABLED no puede ser false")
            if self.TURNSTILE_SECRET in TURNSTILE_TEST_SECRETS:
                errores.append("TURNSTILE_SECRET es una clave de prueba de Cloudflare")
            if not self.turnstile_hosts_list:
                errores.append("TURNSTILE_ALLOWED_HOSTS es obligatorio")

        if errores:
            raise ValueError(
                f"Configuración insegura para APP_ENV={self.APP_ENV}: " + "; ".join(errores)
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings cacheado: se lee el entorno una sola vez por proceso."""
    return Settings()
