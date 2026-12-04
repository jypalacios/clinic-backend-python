import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models.appointment import Appointment, UTCNaiveDateTime
from app.models.doctor import Doctor as _Doctor
from app.models.patient import Patient as _Patient
from app.models.sexo import Sexo as _Sexo
from app.models.specialty import Specialty as _Specialty
from app.models.state import State
from app.repositories.appointment_repository import AppointmentRepository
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
            fecha_horaf=datetime(2030, 1, 1, 0, 10, tzinfo=timezone.utc),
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
                self.assertEqual(appointment.fecha_horaf, data["fecha_hora"] + timedelta(minutes=20 if value else 10))
                self.assertIs(db.add.call_args_list[0].args[0], appointment)

        self.assertFalse(AppointmentCreate(**data).first_time)
        for value in (True, False, None):
            with self.subTest(output_first_time=value):
                result = AppointmentOut.model_validate({
                    **data, "id_appointments": 1, "nom_estado": "PROGRAMADA",
                    "fec_creacion": data["fecha_hora"], "first_time": value,
                    "fecha_horaf": data["fecha_hora"] + timedelta(minutes=10),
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
                self.assertEqual(result.fecha_horaf, data.fecha_hora + timedelta(minutes=20 if value else 10))

    def test_end_time_is_stored_as_utc_and_returned_with_timezone(self):
        converter = UTCNaiveDateTime()
        local_time = datetime(2030, 1, 1, 9, tzinfo=timezone(timedelta(hours=-5)))
        stored = converter.process_bind_param(local_time, None)
        self.assertEqual(stored, datetime(2030, 1, 1, 14))
        self.assertEqual(converter.process_result_value(stored, None), local_time)
        with self.assertRaises(ValueError):
            converter.process_bind_param(datetime(2030, 1, 1), None)

    def test_create_conflict_at_flush_is_reported_and_rolled_back(self):
        db = Mock()
        service = AppointmentService(db)
        service.repo.get_state_by_name = Mock(return_value=State(id_estado=1, nom_estado="PROGRAMADA"))
        original_error = Exception("overlap")
        original_error.diag = SimpleNamespace(constraint_name="ex_appointments_doctor_schedule")
        db.flush.side_effect = IntegrityError("INSERT", {}, original_error)
        data = AppointmentCreate(
            id_patients=2, id_doctors=3, tipo_appointment=5,
            fecha_hora=datetime(2030, 1, 1, tzinfo=timezone.utc),
        )
        with patch.object(service, "_validate_appointment_type"), patch.object(service, "_validate_schedule"):
            with self.assertRaisesRegex(ValueError, "se cruza"):
                service.create_appointment(data, SimpleNamespace(id=1))
        db.rollback.assert_called_once()

    def test_schedule_conflicts_use_intervals_and_exclude_cancelled_and_self(self):
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE estados (id_estado integer PRIMARY KEY, nom_estado text)"))
            connection.execute(text(
                "CREATE TABLE appointments (id_appointments integer PRIMARY KEY, id_doctors integer, "
                "id_estado integer, fecha_hora datetime, fecha_horaf datetime)"
            ))
            connection.execute(text("INSERT INTO estados VALUES (1, 'PROGRAMADA'), (2, 'CANCELADA')"))
            connection.execute(text(
                "INSERT INTO appointments VALUES "
                "(1, 1, 1, '2030-01-01 09:00:00.000000', '2030-01-01 09:20:00.000000'), "
                "(2, 1, 2, '2030-01-01 09:20:00.000000', '2030-01-01 09:30:00.000000')"
            ))
        with Session(engine) as session:
            repo = AppointmentRepository(session)
            start = datetime(2030, 1, 1, 9, tzinfo=timezone.utc)
            self.assertTrue(repo.has_schedule_conflict(1, start + timedelta(minutes=10), start + timedelta(minutes=20)))
            self.assertTrue(repo.has_schedule_conflict(1, start - timedelta(minutes=10), start + timedelta(minutes=1)))
            self.assertFalse(repo.has_schedule_conflict(1, start + timedelta(minutes=20), start + timedelta(minutes=30)))
            self.assertFalse(repo.has_schedule_conflict(2, start, start + timedelta(minutes=20)))
            self.assertFalse(repo.has_schedule_conflict(1, start, start + timedelta(minutes=20), 1))
        engine.dispose()

    def test_reactivating_cancelled_appointment_checks_its_full_duration(self):
        service = AppointmentService(Mock())
        cancelled = State(id_estado=2, nom_estado="CANCELADA")
        scheduled = State(id_estado=1, nom_estado="PROGRAMADA")
        appointment = Appointment(id_appointments=1, id_patients=2, first_time=True)
        appointment.state = cancelled
        service.repo.get_by_id = Mock(return_value=appointment)
        service.repo.get_state_by_name = Mock(return_value=scheduled)
        service.repo.get_active_patient = Mock(return_value=True)
        service.repo.get_active_doctor = Mock(return_value=True)
        service.repo.has_schedule_conflict = Mock(return_value=True)
        start = datetime(2030, 1, 1, 9, tzinfo=timezone.utc)
        data = AppointmentUpdate(id_doctors=3, fecha_hora=start, estado="PROGRAMADA")

        with self.assertRaisesRegex(ValueError, "se cruza"):
            service.update_appointment(1, data, SimpleNamespace(id=1))
        service.repo.has_schedule_conflict.assert_called_once_with(3, start, start + timedelta(minutes=20), 1)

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
