"""
Verificación de Cloudflare Turnstile como dependencia de FastAPI.

Uso:
    @router.post("/login", dependencies=[Depends(require_turnstile)])

El frontend envía el token en la cabecera `X-Turnstile-Token`. Como las
dependencias de la ruta se resuelven antes que el cuerpo de la función, el
captcha se valida antes de calcular hashes de contraseña o consultar usuarios.
"""
import logging

<<<<<<< HEAD
import httpx  # type: ignore
=======
import httpx
>>>>>>> origin/main
from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def require_turnstile(
    request: Request,
    x_turnstile_token: str | None = Header(default=None),
) -> None:
    settings = get_settings()

    # Solo puede estar desactivado en desarrollo (lo garantiza Settings).
    if not settings.TURNSTILE_ENABLED:
        return

    if not x_turnstile_token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Verificación requerida")

    payload = {"secret": settings.TURNSTILE_SECRET, "response": x_turnstile_token}
    # Detrás de nginx/ngrok esta IP es la del proxy salvo que uvicorn use --proxy-headers.
    if request.client:
        payload["remoteip"] = request.client.host

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.post(VERIFY_URL, data=payload)
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        # Fail closed: si no se puede validar, no se permite el acceso.
        logger.error("No se pudo contactar con Turnstile: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "No se pudo validar la verificación",
        ) from exc

    if not data.get("success"):
        logger.warning("Turnstile rechazado: %s", data.get("error-codes"))
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Verificación inválida")

    # Confirma que el token se generó en uno de nuestros dominios.
    hosts = settings.turnstile_hosts_list
    if hosts and data.get("hostname") not in hosts:
        logger.warning("Turnstile con hostname no permitido: %s", data.get("hostname"))
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Verificación inválida")
