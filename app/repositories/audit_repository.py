from sqlalchemy import text
from sqlalchemy.orm import Session


class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self) -> list[dict]:
        rows = self.db.execute(
            text(
                "SELECT id_logs, timestamp, user_id, usuario, nombre_usuario, "
                "nom_role, accion, CAST(ip AS TEXT) AS ip, detalle "
                "FROM public.v_audit_logs "
                "ORDER BY timestamp DESC, id_logs DESC"
            )
        ).mappings()
        return [dict(row) for row in rows]
