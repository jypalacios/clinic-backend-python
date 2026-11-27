from sqlalchemy import text
from sqlalchemy.orm import Session


class AnalysisRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_types(self) -> list[dict]:
        return [
            dict(row)
            for row in self.db.execute(
                text(
                    "SELECT id_tipo_appointment, trim(nom_tipo_appointment) AS nom_tipo_appointment "
                    "FROM v_cli_tipo_appointment ORDER BY nom_tipo_appointment, id_tipo_appointment"
                )
            ).mappings()
        ]

    def list_groups(self) -> list[dict]:
        return [
            dict(row)
            for row in self.db.execute(
                text(
                    "SELECT id_hcgeneral, trim(det_hcgeneral) AS det_hcgeneral "
                    "FROM cli_hc_general ORDER BY det_hcgeneral, id_hcgeneral"
                )
            ).mappings()
        ]

    def list_assignments(self, type_id: int, group_id: int | None = None) -> list[dict]:
        group_filter = (
            "AND EXISTS (SELECT 1 FROM cli_hc_detalle d "
            "WHERE d.id_hc_detalle = v_cli_hc_appointment.id_hc_detalle "
            "AND d.id_hc_general = :group_id) "
            if group_id is not None else ""
        )
        params = {"type_id": type_id}
        if group_id is not None:
            params["group_id"] = group_id
        return [
            dict(row)
            for row in self.db.execute(
                text(
                    "SELECT id_hc_appointment, id_tipo_appointment, "
                    "trim(nom_tipo_appointment) AS nom_tipo_appointment, id_hc_detalle, "
                    "trim(det_hc_general) AS det_hc_general FROM v_cli_hc_appointment "
                    "WHERE id_tipo_appointment = :type_id "
                    f"{group_filter}ORDER BY det_hc_general, id_hc_appointment"
                ),
                params,
            ).mappings()
        ]

    def create_detail(self, group_id: int, detail: str, user_id: int, ip: str | None) -> int:
        return self.db.execute(
            text("CALL sp_crear_cli_hc_detalle(NULL, :group_id, :detail, :user_id, :ip)"),
            {"group_id": group_id, "detail": detail, "user_id": user_id, "ip": ip},
        ).scalar_one()

    def create(self, type_id: int, detail_id: int, user_id: int) -> None:
        self.db.execute(
            text("CALL sp_crear_cli_hc_appointment(:type_id, :detail_id, :user_id)"),
            {"type_id": type_id, "detail_id": detail_id, "user_id": user_id},
        )

    def update(self, assignment_id: int, type_id: int, detail_id: int, user_id: int) -> None:
        self.db.execute(
            text("CALL sp_actualizar_cli_hc_appointment(:id, :detail_id, :type_id, :user_id)"),
            {"id": assignment_id, "type_id": type_id, "detail_id": detail_id, "user_id": user_id},
        )
