import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.api.v1.analysis import create_assignment, create_detail, list_assignments, list_groups, router, update_assignment
from app.core.deps import _has_permission
from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.analysis_schema import AnalysisAssignment, AnalysisDetailCreate
from app.services.analysis_service import AnalysisNotFoundError, AnalysisService


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.service = AnalysisService(self.db)
        self.data = AnalysisAssignment(id_tipo_appointment=3, id_hc_detalle=8)

    def test_create_calls_procedure_in_order_with_authenticated_user(self):
        self.service.save(self.data, user_id=12)
        statement, params = self.db.execute.call_args.args
        self.assertEqual(str(statement), "CALL sp_crear_cli_hc_appointment(:type_id, :detail_id, :user_id)")
        self.assertEqual(params, {"type_id": 3, "detail_id": 8, "user_id": 12})
        self.db.commit.assert_called_once()

    def test_update_calls_procedure_in_declared_order(self):
        self.service.save(self.data, user_id=12, assignment_id=21)
        statement, params = self.db.execute.call_args.args
        self.assertEqual(str(statement), "CALL sp_actualizar_cli_hc_appointment(:id, :detail_id, :type_id, :user_id)")
        self.assertEqual(params, {"id": 21, "type_id": 3, "detail_id": 8, "user_id": 12})
        self.db.commit.assert_called_once()

    def test_create_detail_and_assignment_are_committed_together(self):
        self.db.execute.return_value.scalar_one.return_value = 42
        data = AnalysisDetailCreate(id_tipo_appointment=3, id_hc_general=2, detalle="  Nuevo detalle  ")
        self.assertEqual(self.service.create_detail(data, user_id=12, ip="127.0.0.1"), 42)
        first, second = self.db.execute.call_args_list
        self.assertEqual(str(first.args[0]), "CALL sp_crear_cli_hc_detalle(NULL, :group_id, :detail, :user_id, :activo, :ip)")
        self.assertEqual(first.args[1], {"group_id": 2, "detail": "Nuevo detalle", "user_id": 12, "activo": True, "ip": "127.0.0.1"})
        self.assertEqual(str(second.args[0]), "CALL sp_crear_cli_hc_appointment(:type_id, :detail_id, :user_id)")
        self.assertEqual(second.args[1], {"type_id": 3, "detail_id": 42, "user_id": 12})
        self.db.commit.assert_called_once()

    def test_assignment_failure_rolls_back_new_detail(self):
        result = Mock()
        result.scalar_one.return_value = 42
        original = Exception("foreign key")
        original.pgcode = "23503"
        self.db.execute.side_effect = [result, DBAPIError("CALL", {}, original)]
        data = AnalysisDetailCreate(id_tipo_appointment=3, id_hc_general=2, detalle="Detalle")
        with self.assertRaises(ValueError):
            self.service.create_detail(data, user_id=12, ip=None)
        self.db.rollback.assert_called_once()
        self.db.commit.assert_not_called()

    def test_detail_creation_failure_rolls_back_and_does_not_assign(self):
        original = Exception("foreign key")
        original.pgcode = "23503"
        self.db.execute.side_effect = DBAPIError("CALL", {}, original)
        data = AnalysisDetailCreate(id_tipo_appointment=3, id_hc_general=2, detalle="Detalle")
        with self.assertRaises(ValueError):
            self.service.create_detail(data, user_id=12, ip=None)
        self.db.execute.assert_called_once()
        self.db.rollback.assert_called_once()
        self.db.commit.assert_not_called()

    def test_detail_validation_rejects_empty_or_oversized_values(self):
        for detail in ("   ", "a" * 256):
            with self.subTest(detail=detail), self.assertRaises(ValidationError):
                AnalysisDetailCreate(id_tipo_appointment=3, id_hc_general=2, detalle=detail)
        for type_id, group_id in ((0, 2), (3, 0)):
            with self.subTest(type_id=type_id, group_id=group_id), self.assertRaises(ValidationError):
                AnalysisDetailCreate(id_tipo_appointment=type_id, id_hc_general=group_id, detalle="Detalle")

    def test_create_detail_route_uses_authenticated_user_and_client_ip(self):
        data = AnalysisDetailCreate(id_tipo_appointment=3, id_hc_general=2, detalle="Detalle")
        user = SimpleNamespace(id=12)
        request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        with patch("app.api.v1.analysis.AnalysisService") as service_class:
            service_class.return_value.create_detail.return_value = 42
            self.assertEqual(create_detail(data, request, self.db, user), {"id_hc_detalle": 42})
            service_class.return_value.create_detail.assert_called_once_with(data, 12, "127.0.0.1")
            service_class.return_value.create_detail.side_effect = ValueError("Grupo inexistente")
            with self.assertRaises(HTTPException) as exc:
                create_detail(data, request, self.db, user)
            self.assertEqual(exc.exception.status_code, 400)

    def test_database_errors_roll_back_and_are_translated(self):
        for state, expected in (("23503", ValueError), ("P0002", AnalysisNotFoundError), ("XX000", DBAPIError)):
            with self.subTest(state=state):
                db = Mock()
                original = Exception("database error")
                original.pgcode = state
                db.execute.side_effect = DBAPIError("CALL", {}, original)
                with self.assertRaises(expected):
                    AnalysisService(db).save(self.data, 12, 21)
                db.rollback.assert_called_once()
                db.commit.assert_not_called()

    def test_assignments_are_filtered_by_selected_type(self):
        db = Mock()
        db.execute.return_value.mappings.return_value = []
        self.assertEqual(AnalysisRepository(db).list_assignments(3), [])
        statement, params = db.execute.call_args.args
        self.assertIn("FROM v_cli_hc_appointment", str(statement))
        self.assertIn("WHERE id_tipo_appointment = :type_id", str(statement))
        self.assertEqual(params, {"type_id": 3})

    def test_group_catalog_and_assignments_are_filtered_by_type_and_group(self):
        engine = create_engine("sqlite://")
        with Session(engine) as db:
            db.execute(text(
                "CREATE TABLE cli_hc_general (id_hcgeneral integer, det_hcgeneral text, "
                "id_espect integer, activo boolean, usu_creacion integer, fec_creacion text, "
                "usu_modificacion integer, fec_modificacion text)"
            ))
            db.execute(text("CREATE TABLE cli_hc_detalle (id_hc_detalle integer, id_hc_general integer, activo boolean)"))
            db.execute(text("CREATE TABLE users (id integer, usuario text)"))
            db.execute(text(
                "CREATE TABLE v_cli_hc_general (id_hcgeneral integer, det_hcgeneral text, "
                "id_espect integer, activo boolean, usu_creacion integer, usuario_creacion text, "
                "fec_creacion text, usu_modificacion integer, usuario_modificacion text, fec_modificacion text)"
            ))
            db.execute(text(
                "CREATE TABLE v_cli_hc_appointment (id_hc_appointment integer, id_tipo_appointment integer, "
                "nom_tipo_appointment text, id_hc_detalle integer, det_hc_general text)"
            ))
            db.execute(text(
                "INSERT INTO cli_hc_general VALUES "
                "(1, ' Grupo A ', 10, 1, NULL, NULL, NULL, NULL), "
                "(2, 'Grupo B', 20, 1, NULL, NULL, NULL, NULL), "
                "(3, 'Sin detalles', 30, 1, NULL, NULL, NULL, NULL)"
            ))
            db.execute(text("INSERT INTO cli_hc_detalle VALUES (11, 1, 1), (12, 1, 1), (21, 2, 1)"))
            db.execute(text(
                "INSERT INTO v_cli_hc_general VALUES "
                "(1, ' Grupo A ', 10, 1, NULL, NULL, NULL, NULL, NULL, NULL), "
                "(2, 'Grupo B', 20, 1, NULL, NULL, NULL, NULL, NULL, NULL), "
                "(3, 'Sin detalles', 30, 1, NULL, NULL, NULL, NULL, NULL, NULL)"
            ))
            db.execute(text(
                "INSERT INTO v_cli_hc_appointment VALUES "
                "(1, 3, 'Cita', 11, 'A'), (2, 3, 'Cita', 21, 'B'), (3, 4, 'Otra', 12, 'C')"
            ))
            repo = AnalysisRepository(db)
            groups = repo.list_groups()
            self.assertEqual([row["id_hcgeneral"] for row in groups], [1, 2, 3])
            self.assertEqual([row["det_hcgeneral"] for row in groups], ["Grupo A", "Grupo B", "Sin detalles"])
            self.assertEqual([row["id_hc_appointment"] for row in repo.list_assignments(3, 1)], [1])
            self.assertEqual([row["id_hc_appointment"] for row in repo.list_assignments(3, 2)], [2])
            self.assertEqual(repo.list_assignments(3, 3), [])
            self.assertEqual([row["id_hc_appointment"] for row in repo.list_assignments(3)], [1, 2])
        engine.dispose()

    def test_group_and_assignment_routes_forward_filters(self):
        user = SimpleNamespace(id=12)
        with patch("app.api.v1.analysis.AnalysisService") as service_class:
            service = service_class.return_value
            list_groups(self.db, user)
            service.list_groups.assert_called_once_with()
            list_assignments(3, 2, self.db, user)
            service.list_assignments.assert_called_once_with(3, 2)

    def test_invalid_identifiers_are_rejected(self):
        for values in (
            {"id_tipo_appointment": 0, "id_hc_detalle": 1},
            {"id_tipo_appointment": 1, "id_hc_detalle": -1},
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                AnalysisAssignment(**values)

    def test_routes_use_authenticated_user_and_translate_errors(self):
        user = SimpleNamespace(id=12)
        with patch("app.api.v1.analysis.AnalysisService") as service_class:
            service = service_class.return_value
            create_assignment(self.data, self.db, user)
            service.save.assert_called_once_with(self.data, 12)
            service.save.reset_mock()
            update_assignment(21, self.data, self.db, user)
            service.save.assert_called_once_with(self.data, 12, 21)
            service.save.side_effect = AnalysisNotFoundError("La asociación no existe.")
            with self.assertRaises(HTTPException) as exc:
                update_assignment(21, self.data, self.db, user)
            self.assertEqual(exc.exception.status_code, 404)
            service.save.side_effect = ValueError("Detalle inexistente")
            with self.assertRaises(HTTPException) as exc:
                create_assignment(self.data, self.db, user)
            self.assertEqual(exc.exception.status_code, 400)

    def test_details_reuse_existing_catalog(self):
        self.db.execute.return_value.mappings.return_value = [
            {"id_hc_detalle": 8, "id_hc_general": 2, "detalle": "Detalle", "general": "General", "activo": True}
        ]
        self.assertEqual(self.service.list_details()[0]["id_hc_detalle"], 8)

    def test_route_permissions_enforce_read_and_write_separately(self):
        view_user = SimpleNamespace(role=SimpleNamespace(permisos=["analysis.view"]))
        manage_user = SimpleNamespace(role=SimpleNamespace(permisos=["analysis.manage"]))
        no_user = SimpleNamespace(role=SimpleNamespace(permisos=[]))
        for route in router.routes:
            permission_dependency = next(
                dep.call for dep in route.dependant.dependencies
                if getattr(dep.call, "__name__", "") == "dependency"
            )
            permission_dependency(manage_user)
            with self.assertRaises(HTTPException) as exc:
                permission_dependency(no_user)
            self.assertEqual(exc.exception.status_code, 403)
            if "GET" in route.methods:
                permission_dependency(view_user)
            else:
                with self.assertRaises(HTTPException):
                    permission_dependency(view_user)
        self.assertTrue(_has_permission({"analysis.manage"}, "analysis.view"))


if __name__ == "__main__":
    unittest.main()
