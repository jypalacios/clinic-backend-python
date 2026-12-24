from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.antecedent_schema import (
    AntecedentInput,
    SubAntecedentInput,
    SubAntecedentLevel1Input,
)


class AntecedentRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_antecedents(self) -> list[dict]:
        return [dict(row) for row in self.db.execute(text(
            "SELECT id_cli_antecedente, trim(det_cli_antecedente) AS det_cli_antecedente, "
            "activo, secuencia "
            "FROM public.cli_antecedentes "
            "ORDER BY secuencia NULLS LAST, det_cli_antecedente, id_cli_antecedente"
        )).mappings()]

    def list_specialties(self) -> list[dict]:
        return [dict(row) for row in self.db.execute(text(
            "SELECT id_espect, nom_espect FROM public.espect ORDER BY nom_espect, id_espect"
        )).mappings()]

    def list_sub_antecedents(self) -> list[dict]:
        return [dict(row) for row in self.db.execute(text(
            "SELECT s.id_sub_antecedente, s.id_cli_antecedente, s.det_sub_antecedente, "
            "s.id_espect, a.det_cli_antecedente, e.nom_espect, s.activo, s.secuencia "
            "FROM public.cli_sub_antecedentes s "
            "JOIN public.cli_antecedentes a ON a.id_cli_antecedente = s.id_cli_antecedente "
            "JOIN public.espect e ON e.id_espect = s.id_espect "
            "ORDER BY a.secuencia NULLS LAST, s.secuencia NULLS LAST, "
            "a.det_cli_antecedente, e.nom_espect, s.det_sub_antecedente, s.id_sub_antecedente"
        )).mappings()]

    def list_sub_antecedents_level1(self) -> list[dict]:
        return [dict(row) for row in self.db.execute(text(
            "SELECT l1.id_sub_l1_antecedente, l1.id_sub_antecedente, "
            "trim(l1.det_sub_l1_antecedente) AS det_sub_l1_antecedente, "
            "l1.activo, l1.secuencia, trim(s.det_sub_antecedente) AS det_sub_antecedente, "
            "trim(a.det_cli_antecedente) AS det_cli_antecedente "
            "FROM public.cli_sub_l1_antecedentes l1 "
            "JOIN public.cli_sub_antecedentes s ON s.id_sub_antecedente = l1.id_sub_antecedente "
            "JOIN public.cli_antecedentes a ON a.id_cli_antecedente = s.id_cli_antecedente "
            "ORDER BY a.secuencia NULLS LAST, s.secuencia NULLS LAST, "
            "l1.secuencia NULLS LAST, l1.det_sub_l1_antecedente, l1.id_sub_l1_antecedente"
        )).mappings()]

    def lock_sub_antecedent(self, item_id: int) -> bool:
        return self.db.execute(text(
            "SELECT 1 FROM public.cli_sub_antecedentes WHERE id_sub_antecedente = :id FOR UPDATE"
        ), {"id": item_id}).first() is not None

    def lock_antecedent(self, item_id: int) -> bool:
        return self.db.execute(text(
            "SELECT 1 FROM public.cli_antecedentes WHERE id_cli_antecedente = :id FOR UPDATE"
        ), {"id": item_id}).first() is not None

    def lock_sub_antecedent_level1(self, item_id: int) -> bool:
        return self.db.execute(text(
            "SELECT 1 FROM public.cli_sub_l1_antecedentes WHERE id_sub_l1_antecedente = :id FOR UPDATE"
        ), {"id": item_id}).first() is not None

    def save_antecedent(
        self,
        data: AntecedentInput,
        user_id: int,
        item_id: int | None = None,
    ) -> None:
        params: dict[str, int | str | bool | None] = {
            "detail": data.det_cli_antecedente,
            "user_id": user_id,
            "active": data.activo,
            "sequence": data.secuencia,
        }
        if item_id is None:
            sql = (
                "CALL public.sp_crear_cli_antecedentes("
                ":detail, :user_id, :active, :sequence)"
            )
        else:
            sql = (
                "CALL public.sp_actualizar_cli_antecedentes("
                ":id, :detail, :user_id, :active, :sequence)"
            )
            params["id"] = item_id
        self.db.execute(text(sql), params)

    def save(self, data: SubAntecedentInput, user_id: int, item_id: int | None = None) -> None:
        params: dict[str, int | str | bool | None] = {
            "antecedent_id": data.id_cli_antecedente,
            "detail": data.det_sub_antecedente,
            "specialty_id": data.id_espect,
            "user_id": user_id,
            "active": data.activo,
            "sequence": data.secuencia,
        }
        if item_id is None:
            sql = (
                "CALL public.sp_crear_cli_sub_antecedentes("
                ":antecedent_id, :detail, :specialty_id, :user_id, :active, :sequence)"
            )
        else:
            sql = (
                "CALL public.sp_actualizar_cli_sub_antecedentes("
                ":id, :antecedent_id, :detail, :specialty_id, :user_id, :active, :sequence)"
            )
            params["id"] = item_id
        self.db.execute(text(sql), params)

    def save_sub_antecedent_level1(
        self,
        data: SubAntecedentLevel1Input,
        user_id: int,
        item_id: int | None = None,
    ) -> None:
        params: dict[str, int | str | bool | None] = {
            "sub_antecedent_id": data.id_sub_antecedente,
            "detail": data.det_sub_l1_antecedente,
            "user_id": user_id,
            "active": data.activo,
            "sequence": data.secuencia,
        }
        if item_id is None:
            sql = (
                "CALL public.sp_insertar_cli_sub_l1_antecedentes("
                ":sub_antecedent_id, :detail, :user_id, :active, :sequence)"
            )
        else:
            sql = (
                "CALL public.sp_actualizar_cli_sub_l1_antecedentes("
                ":id, :sub_antecedent_id, :detail, :user_id, :active, :sequence)"
            )
            params["id"] = item_id
        self.db.execute(text(sql), params)
