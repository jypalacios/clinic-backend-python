import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError

from app.models.appointment import Appointment
from app.models.doctor import Doctor as _Doctor
from app.models.patient import Patient as _Patient
from app.models.sexo import Sexo as _Sexo
from app.models.specialty import Specialty as _Specialty
from app.models.state import State
from app.schemas.appointment_schema import AppointmentCreate, AppointmentOut, AppointmentTypeOut, AppointmentUpdate
from app.services.appointment_service import AppointmentService


class AppointmentSchemaTests(unittest.TestCase):
    def test_output_uses_nom_estado_for_orm_estado_attribute(self):
        self.assertIn("id_estado", Appointment.__table__.columns)
        self.assertNotIn("estado", Appointment.__table__.columns)
        self.assertIn("tipo_appointment", Appointment.__table__.columns)

        appointment = Appointment(
            id_appointments=1,
            id_patients=2,
            id_doctors=3,
            tipo_appointment=5,
            fecha_hora=datetime(2030, 1, 1, tzinfo=timezone.utc),
            id_estado=4,
            fec_creacion=datetime(2029, 12, 1, tzinfo=timezone.utc),
        )
        appointment.state = State(nom_estado="PROGRAMADA")

        result = AppointmentOut.model_validate(appointment).model_dump()

        self.assertEqual(result["nom_estado"], "PROGRAMADA")
        self.assertEqual(result["tipo_appointment"], 5)
        self.assertNotIn("estado", result)

    def test_create_requires_positive_appointment_type(self):
        appointment_data = {
            "id_patients": 2,
            "id_doctors": 3,
            "fecha_hora": datetime(2030, 1, 1, tzinfo=timezone.utc),
        }
        with self.assertRaises(ValidationError):
            AppointmentCreate.model_validate(appointment_data)

        with self.assertRaises(ValidationError):
            AppointmentCreate.model_validate({**appointment_data, "tipo_appointment": 0})

        result = AppointmentCreate.model_validate({**appointment_data, "tipo_appointment": 5})
        self.assertEqual(result.tipo_appointment, 5)

    def test_appointment_type_output_includes_logo_and_path(self):
        result = AppointmentTypeOut.model_validate(
            {
                "id_tipo_appointment": 5,
                "nom_tipo_appointment": "Consulta",
                "logo": "aGVsbG8=",
                "path": "/assets/consulta.png",
            }
        )

        self.assertEqual(result.logo, "aGVsbG8=")
        self.assertEqual(result.path, "/assets/consulta.png")

    def test_create_persists_first_time_and_output_preserves_nullable_values(self):
        data = {
            "id_patients": 2,
            "id_doctors": 3,
            "tipo_appointment": 5,
            "fecha_hora": datetime(2030, 1, 1, tzinfo=timezone.utc),
        }
        for value in (True, False):
            with self.subTest(first_time=value):
                db = Mock()
                service = AppointmentService(db)
                service.repo.get_state_by_name = Mock(return_value=State(id_estado=4, nom_estado="PROGRAMADA"))
                with patch.object(service, "_validate_appointment_type"), patch.object(
                    service, "_validate_schedule"
                ), patch.object(service, "_commit", side_effect=lambda appointment: appointment):
                    appointment = service.create_appointment(
                        AppointmentCreate(**data, first_time=value), SimpleNamespace(id=1)
                    )
                self.assertIs(appointment.first_time, value)
                self.assertIs(db.add.call_args_list[0].args[0], appointment)

        self.assertFalse(AppointmentCreate(**data).first_time)
        for value in (True, False, None):
            with self.subTest(output_first_time=value):
                result = AppointmentOut.model_validate({
                    **data, "id_appointments": 1, "nom_estado": "PROGRAMADA",
                    "fec_creacion": data["fecha_hora"], "first_time": value,
                })
                self.assertIs(result.model_dump()["first_time"], value)

    def test_reschedule_preserves_first_time(self):
        for value in (True, False, None):
            with self.subTest(first_time=value):
                db = Mock()
                service = AppointmentService(db)
                state = State(id_estado=4, nom_estado="PROGRAMADA")
                appointment = Appointment(id_appointments=1, id_patients=2, first_time=value)
                appointment.state = state
                service.repo.get_by_id = Mock(return_value=appointment)
                service.repo.get_state_by_name = Mock(return_value=state)
                data = AppointmentUpdate(id_doctors=3, fecha_hora=datetime(2030, 1, 1, tzinfo=timezone.utc))
                with patch.object(service, "_validate_schedule"), patch.object(
                    service, "_commit", side_effect=lambda updated: updated
                ):
                    result = service.update_appointment(1, data, SimpleNamespace(id=1))
                self.assertIs(result.first_time, value)

    def test_finalize_preserves_database_errors_for_missing_procedure(self):
        db = Mock()
        service = AppointmentService(db)
        appointment = SimpleNamespace(nom_estado="CONFIRMADA", id_estado=1, state=None)
        service.repo.get_by_id = Mock(return_value=appointment)
        service.repo.get_state_by_name = Mock(return_value=State(id_estado=2, nom_estado="ATENDIDA"))
        original_error = Exception("procedure does not exist")
        original_error.sqlstate = "42883"
        service.repo.finalize = Mock(side_effect=DBAPIError("CALL", {}, original_error))
        user = SimpleNamespace(id=1, role=SimpleNamespace(permisos=["appointments.manage"]))

        with self.assertRaises(DBAPIError):
            service.finalize_appointment(49, user)
        db.rollback.assert_called_once()

    def test_finalize_reports_database_check_violations(self):
        db = Mock()
        service = AppointmentService(db)
        appointment = SimpleNamespace(nom_estado="CONFIRMADA", id_estado=1, state=None)
        service.repo.get_by_id = Mock(return_value=appointment)
        service.repo.get_state_by_name = Mock(return_value=State(id_estado=2, nom_estado="ATENDIDA"))
        original_error = Exception("La fecha de finalización no puede ser anterior a la fecha de ingreso")
        original_error.sqlstate = "23514"
        service.repo.finalize = Mock(side_effect=DBAPIError("CALL", {}, original_error))
        user = SimpleNamespace(id=1, role=SimpleNamespace(permisos=["appointments.manage"]))

        with self.assertRaisesRegex(ValueError, "fecha de ingreso"):
            service.finalize_appointment(49, user)
        db.rollback.assert_called_once()


if __name__ == "__main__":
    unittest.main()
