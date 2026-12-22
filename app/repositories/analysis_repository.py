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
                    "SELECT hg.id_hcgeneral, trim(hg.det_hcgeneral) AS det_hcgeneral, hg.id_espect, "
                    "hg.activo, hg.usu_creacion, u.usuario AS usuario_creacion, hg.fec_creacion, "
                    "hg.usu_modificacion, u_mod.usuario AS usuario_modificacion, hg.fec_modificacion "
                    "FROM cli_hc_general hg "
                    "LEFT JOIN users u ON u.id = hg.usu_creacion "
                    "LEFT JOIN users u_mod ON u_mod.id = hg.usu_modificacion "
                    "ORDER BY det_hcgeneral, hg.id_hcgeneral"
                )
            ).mappings()
        ]

    def get_group(self, group_id: int) -> dict | None:
        row = self.db.execute(
            text(
                "SELECT hg.id_hcgeneral, trim(hg.det_hcgeneral) AS det_hcgeneral, hg.id_espect, "
                "hg.activo, hg.usu_creacion, u.usuario AS usuario_creacion, hg.fec_creacion, "
                "hg.usu_modificacion, u_mod.usuario AS usuario_modificacion, hg.fec_modificacion "
                "FROM cli_hc_general hg "
                "LEFT JOIN users u ON u.id = hg.usu_creacion "
                "LEFT JOIN users u_mod ON u_mod.id = hg.usu_modificacion "
                "WHERE hg.id_hcgeneral = :id"
            ),
            {"id": group_id},
        ).mappings().first()
        return dict(row) if row else None

    def list_details(self) -> list[dict]:
        return [
            dict(row)
            for row in self.db.execute(
                text(
                    "SELECT hd.id_hc_detalle, hd.id_hc_general, "
                    "trim(hg.det_hcgeneral) AS general, trim(hd.det_hc_general) AS detalle, "
                    "hd.activo, hd.usu_creacion, u.usuario AS usuario_creacion, hd.fec_creacion, "
                    "hd.usu_modificacion, u_mod.usuario AS usuario_modificacion, hd.fec_modificacion "
                    "FROM cli_hc_detalle hd "
                    "JOIN cli_hc_general hg ON hg.id_hcgeneral = hd.id_hc_general "
                    "LEFT JOIN users u ON u.id = hd.usu_creacion "
                    "LEFT JOIN users u_mod ON u_mod.id = hd.usu_modificacion "
                    "ORDER BY general, detalle, hd.id_hc_detalle"
                )
            ).mappings()
        ]

    def get_detail(self, detail_id: int) -> dict | None:
        row = self.db.execute(
            text(
                "SELECT hd.id_hc_detalle, hd.id_hc_general, "
                "trim(hg.det_hcgeneral) AS general, trim(hd.det_hc_general) AS detalle, "
                "hd.activo, hd.usu_creacion, u.usuario AS usuario_creacion, hd.fec_creacion, "
                "hd.usu_modificacion, u_mod.usuario AS usuario_modificacion, hd.fec_modificacion "
                "FROM cli_hc_detalle hd "
                "JOIN cli_hc_general hg ON hg.id_hcgeneral = hd.id_hc_general "
                "LEFT JOIN users u ON u.id = hd.usu_creacion "
                "LEFT JOIN users u_mod ON u_mod.id = hd.usu_modificacion "
                "WHERE hd.id_hc_detalle = :id"
            ),
            {"id": detail_id},
        ).mappings().first()
        return dict(row) if row else None

    def list_assignments(self, type_id: int, group_id: int | None = None) -> list[dict]:
        group_filter = (
            "AND EXISTS (SELECT 1 FROM cli_hc_detalle d "
            "JOIN cli_hc_general g ON g.id_hcgeneral = d.id_hc_general "
            "WHERE d.id_hc_detalle = v_cli_hc_appointment.id_hc_detalle "
            "AND d.id_hc_general = :group_id AND d.activo AND g.activo) "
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
                    "AND EXISTS (SELECT 1 FROM cli_hc_detalle d "
                    "JOIN cli_hc_general g ON g.id_hcgeneral = d.id_hc_general "
                    "WHERE d.id_hc_detalle = v_cli_hc_appointment.id_hc_detalle "
                    "AND d.activo AND g.activo) "
                    f"{group_filter}ORDER BY det_hc_general, id_hc_appointment"
                ),
                params,
            ).mappings()
        ]

    def create_detail(self, group_id: int, detail: str, user_id: int, ip: str | None, active: bool = True) -> int:
        return self.db.execute(
            text(
                "CALL sp_crear_cli_hc_detalle(NULL, :group_id, :detail, :user_id, "
                ":activo, :ip)"
            ),
            {"group_id": group_id, "detail": detail, "user_id": user_id, "activo": active, "ip": ip},
        ).scalar_one()

    def create_detail_with_active(self, group_id: int, detail: str, active: bool, user_id: int, ip: str | None) -> int:
        return self.db.execute(
            text(
                "CALL sp_crear_cli_hc_detalle(NULL, :group_id, :detail, :user_id, "
                ":activo, :ip)"
            ),
            {"group_id": group_id, "detail": detail, "user_id": user_id, "activo": active, "ip": ip},
        ).scalar_one()

    def update_detail(self, detail_id: int, group_id: int | None, detail: str | None,
                      active: bool | None, user_id: int, ip: str | None) -> None:
        self.db.execute(
            text(
                "CALL sp_actualizar_cli_hc_detalle(:id, :group_id, :detail, "
                ":user_id, :activo, :ip)"
            ),
            {"id": detail_id, "group_id": group_id, "detail": detail,
             "user_id": user_id, "activo": active, "ip": ip},
        )

    def create_group(self, name: str, specialty_id: int, active: bool, user_id: int, ip: str | None) -> int:
        return self.db.execute(
            text(
                "CALL sp_crear_cli_hc_general(NULL, :name, :specialty_id, "
                ":activo, :user_id, :ip)"
            ),
            {"name": name, "specialty_id": specialty_id, "activo": active, "user_id": user_id, "ip": ip},
        ).scalar_one()

    def update_group(self, group_id: int, name: str | None, specialty_id: int | None,
                     active: bool | None, user_id: int, ip: str | None) -> None:
        self.db.execute(
            text(
                "CALL sp_actualizar_cli_hc_general(:id, :name, :specialty_id, "
                ":activo, :user_id, :ip)"
            ),
            {"id": group_id, "name": name, "specialty_id": specialty_id,
             "activo": active, "user_id": user_id, "ip": ip},
        )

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
