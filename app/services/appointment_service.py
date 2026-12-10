from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.audit_log import AuditLog
from app.models.user import User
from app.repositories.appointment_repository import AppointmentRepository
from app.schemas.appointment_schema import (
    AppointmentCreate,
    AppointmentIngresoUpdate,
    AppointmentUpdate,
)


WAITING_ROOM_STATE = "EN SALA DE ESPERA"
APPOINTMENT_STATES = (
    "PROGRAMADA",
    "CONFIRMADA",
    WAITING_ROOM_STATE,
    "ATENDIDA",
    "CANCELADA",
    "NO_ASISTIO",
)
INACTIVE_STATES = {"CANCELADA", "NO_ASISTIO", "ATENDIDA"}
NON_BLOCKING_STATES = {"CANCELADA", "NO_ASISTIO"}
SCHEDULE_CONFLICT = "El médico ya tiene una cita que se cruza con ese horario"


def appointment_end(fecha_hora: datetime, first_time: bool | None) -> datetime:
    return fecha_hora.astimezone(timezone.utc) + timedelta(minutes=20 if first_time else 10)


class AppointmentService:
    def __init__(self, db: Session):
        self.repo = AppointmentRepository(db)

    def list_states(self) -> list[str]:
        found = {state.nom_estado for state in self.repo.list_appointment_states(APPOINTMENT_STATES)}
        return [name for name in APPOINTMENT_STATES if name in found]

    def list_types(self) -> list[dict[str, int | str]]:
        return self.repo.list_appointment_types()

    def create_appointment(self, data: AppointmentCreate, user: User) -> Appointment:
        self._validate_appointment_type(data.tipo_appointment)
        fecha_horaf = appointment_end(data.fecha_hora, data.first_time)
        self._validate_schedule(data.id_patients, data.id_doctors, data.fecha_hora, fecha_horaf)
        state = self.repo.get_state_by_name(data.estado)
        if state is None:
            raise ValueError(f"El estado de cita '{data.estado}' no está configurado")
        appointment = Appointment(
            id_patients=data.id_patients,
            id_doctors=data.id_doctors,
            tipo_appointment=data.tipo_appointment,
            fecha_hora=data.fecha_hora,
            fecha_horaf=fecha_horaf,
            id_estado=state.id_estado,
            first_time=data.first_time,
            usu_creacion=user.id,
        )
        self.repo.db.add(appointment)
        try:
            self.repo.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        self.repo.db.add(
            AuditLog(
                user_id=user.id,
                accion="CREATE_APPOINTMENT",
                detalle={"id_appointments": appointment.id_appointments},
            )
        )
        return self._commit(appointment)

    def list_appointments(self, user: User | None = None) -> list[Appointment]:
        permissions = set(user.role.permisos if user and user.role else [])
        role_name = user.role.nom_role.strip().casefold() if user and user.role else ""
        if user is not None and (
            "appointments.manage" not in permissions or role_name in {"medico", "médico", "doctor"}
        ):
            return self.repo.list_by_doctor_user(user.id)
        return self.repo.list_all()

    def get_appointment(self, appointment_id: int) -> Appointment | None:
        return self.repo.get_by_id(appointment_id)

    def update_appointment(
        self,
        appointment_id: int,
        data: AppointmentUpdate,
        user: User,
    ) -> Appointment:
        appointment = self.repo.get_by_id(appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cita no encontrada")
        if data.tipo_appointment is not None:
            self._validate_appointment_type(data.tipo_appointment)
        if appointment.nom_estado in INACTIVE_STATES and (
            data.estado is None or data.estado == appointment.nom_estado
        ):
            raise ValueError("No se puede modificar una cita atendida, cancelada o que no asistió sin cambiar su estado")
        new_state_name = data.estado or appointment.nom_estado
        if new_state_name not in APPOINTMENT_STATES:
            raise ValueError(f"Estado de cita no permitido: '{new_state_name}'")
        state = self.repo.get_state_by_name(new_state_name)
        if state is None:
            raise ValueError(f"El estado de cita '{new_state_name}' no está configurado")
        fecha_horaf = appointment_end(data.fecha_hora, appointment.first_time)
        if new_state_name not in INACTIVE_STATES:
            self._validate_schedule(
                appointment.id_patients,
                data.id_doctors,
                data.fecha_hora,
                fecha_horaf,
                exclude_appointment_id=appointment_id,
            )
        elif new_state_name not in NON_BLOCKING_STATES and self.repo.has_schedule_conflict(
            data.id_doctors, data.fecha_hora, fecha_horaf, appointment_id
        ):
            raise ValueError(SCHEDULE_CONFLICT)
        appointment.id_doctors = data.id_doctors
        if data.tipo_appointment is not None:
            appointment.tipo_appointment = data.tipo_appointment
        appointment.fecha_hora = data.fecha_hora
        appointment.fecha_horaf = fecha_horaf
        appointment.id_estado = state.id_estado
        appointment.state = state
        appointment.usu_actualizacion = user.id
        appointment.fec_actualizacion = datetime.now(timezone.utc)
        self.repo.db.add(
            AuditLog(
                user_id=user.id,
                accion="RESCHEDULE_APPOINTMENT",
                detalle={"id_appointments": appointment_id},
            )
        )
        return self._commit(appointment)

    def register_ingreso(
        self,
        appointment_id: int,
        data: AppointmentIngresoUpdate,
        user: User,
    ) -> Appointment:
        appointment = self.repo.get_by_id(appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cita no encontrada")
        if appointment.nom_estado not in {"PROGRAMADA", "CONFIRMADA", WAITING_ROOM_STATE}:
            raise ValueError("Solo se puede dar ingreso a citas programadas, confirmadas o en sala de espera")
        if data.fec_dilatacion is not None and data.fec_dilatacion < data.fec_ingreso:
            raise ValueError("La fecha de dilatación no puede ser anterior a la fecha de ingreso")
        state = self.repo.get_state_by_name(WAITING_ROOM_STATE)
        if state is None:
            raise ValueError(f"El estado de cita '{WAITING_ROOM_STATE}' no está configurado")
        appointment.id_estado = state.id_estado
        appointment.state = state
        appointment.fec_ingreso = data.fec_ingreso
        appointment.fec_dilatacion = data.fec_dilatacion
        appointment.prioridad = data.prioridad
        appointment.usu_actualizacion = user.id
        appointment.fec_actualizacion = datetime.now(timezone.utc)
        self.repo.db.add(
            AuditLog(
                user_id=user.id,
                accion="CHECKIN_APPOINTMENT",
                detalle={"id_appointments": appointment_id},
            )
        )
        return self._commit(appointment)

    def finalize_appointment(self, appointment_id: int, user: User) -> Appointment:
        appointment = self.repo.get_by_id(appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cita no encontrada")
        permissions = set(user.role.permisos if user and user.role else [])
        if "appointments.manage" not in permissions:
            own_ids = {item.id_appointments for item in self.repo.list_by_doctor_user(user.id)}
            if appointment_id not in own_ids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cita no pertenece al médico autenticado")
        if appointment.nom_estado not in {"PROGRAMADA", "CONFIRMADA", WAITING_ROOM_STATE}:
            raise ValueError("Solo se pueden finalizar citas programadas, confirmadas o en sala de espera")
        state = self.repo.get_state_by_name("ATENDIDA")
        if state is None:
            raise ValueError("El estado de cita 'ATENDIDA' no está configurado")
        finished_at = datetime.now(timezone.utc)
        appointment.id_estado = state.id_estado
        appointment.state = state
        try:
            self.repo.db.flush()
            self.repo.finalize(appointment_id, finished_at, user.id)
        except DBAPIError as exc:
            self.repo.db.rollback()
            if getattr(exc.orig, "sqlstate", None) in {"23001", "23514"}:
                raise ValueError(str(exc.orig).splitlines()[0]) from exc
            raise
        return self._commit(appointment)

    def _validate_schedule(
        self,
        patient_id: int,
        doctor_id: int,
        fecha_hora: datetime,
        fecha_horaf: datetime,
        exclude_appointment_id: int | None = None,
    ) -> None:
        if not self.repo.get_active_patient(patient_id):
            raise ValueError("El paciente no existe o está inactivo")
        if not self.repo.get_active_doctor(doctor_id):
            raise ValueError("El médico no existe o está inactivo")
        if fecha_hora <= datetime.now(timezone.utc):
            raise ValueError("La fecha y hora de la cita deben ser futuras")
        if self.repo.has_schedule_conflict(doctor_id, fecha_hora, fecha_horaf, exclude_appointment_id):
            raise ValueError(SCHEDULE_CONFLICT)

    def _validate_appointment_type(self, type_id: int) -> None:
        if not self.repo.appointment_type_exists(type_id):
            raise ValueError("El tipo de cita seleccionado no existe")

    def _commit(self, appointment: Appointment) -> Appointment:
        try:
            self.repo.db.commit()
            self.repo.db.refresh(appointment)
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        return appointment

    def _raise_integrity_error(self, exc: IntegrityError) -> None:
        self.repo.db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint in {"ux_appointments_doctor_hora", "ex_appointments_doctor_schedule"}:
            raise ValueError(SCHEDULE_CONFLICT) from exc
        raise exc
