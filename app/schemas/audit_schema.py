from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id_logs: int
    timestamp: datetime
    user_id: int | None
    usuario: str | None
    nombre_usuario: str | None
    nom_role: str | None
    accion: str
    ip: str | None
    detalle: dict[str, Any] | None
