from datetime import datetime, timedelta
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


class JobLogOut(BaseModel):
    id_log: int
    job_name: str
    inicio: datetime
    fin: datetime | None
    inicio_bogota: datetime
    fin_bogota: datetime | None
    duracion: timedelta | None
    duracion_seg: float | None
    filas_afectadas: int | None
    estado: str
    exitoso: bool
    detalle: str | None
    es_ultima_ejecucion: bool
