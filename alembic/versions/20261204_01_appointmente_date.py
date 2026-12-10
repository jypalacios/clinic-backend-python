"""agregar fecha_horaf a appointments, actualizar sp_insertar_appointment y vistas

Revision ID: 20261204_01
Revises: 20261126_03
Create Date: 2026-12-04 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261204_01"
down_revision = "20261126_03"  # pon aquí tu última migración si existe
branch_labels = None
depends_on = None


SP_INSERTAR_APPOINTMENT = r"""
CREATE OR REPLACE PROCEDURE public.sp_insertar_appointment(
    INOUT p_id      INTEGER,
    p_id_patients   INTEGER,
    p_id_doctors    INTEGER,
    p_fecha_hora    TIMESTAMPTZ,
    p_fecha_horaf   TIMESTAMPTZ,
    p_estado        VARCHAR DEFAULT 'PROGRAMADA',
    p_usu_creacion  INTEGER DEFAULT NULL,
    p_ip            INET    DEFAULT NULL,
    p_id_tipo_appointment INTEGER DEFAULT NULL,
    p_first_time    BOOLEAN DEFAULT NULL
)
LANGUAGE plpgsql AS $$
DECLARE
    v_id_estado INTEGER;
BEGIN
    IF p_fecha_hora <= now() THEN
        RAISE EXCEPTION 'La cita debe programarse en una fecha futura'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM patients WHERE id_patients = p_id_patients AND activo) THEN
        RAISE EXCEPTION 'El paciente % no existe o está inactivo', p_id_patients
            USING ERRCODE = 'P0002';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM doctors WHERE id_doctors = p_id_doctors AND activo) THEN
        RAISE EXCEPTION 'El médico % no existe o está inactivo', p_id_doctors
            USING ERRCODE = 'P0002';
    END IF;

    SELECT id_estado INTO v_id_estado FROM estados WHERE nom_estado = p_estado;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'El estado de cita % no está configurado', p_estado
            USING ERRCODE = 'P0002';
    END IF;

    -- Si el médico ya tiene cita a esa hora, el índice único ux_appointments_doctor_hora lo rechaza
    INSERT INTO appointments (id_patients, id_doctors, fecha_hora, fecha_horaf, id_estado, usu_creacion, tipo_appointment, first_time)
    VALUES (p_id_patients, p_id_doctors, p_fecha_hora, p_fecha_horaf, v_id_estado, p_usu_creacion, p_id_tipo_appointment, p_first_time)
    RETURNING id_appointments INTO p_id;

    CALL sp_registrar_auditoria(p_usu_creacion, 'INSERT_APPOINTMENT',
         jsonb_build_object('id_appointments', p_id, 'id_patients', p_id_patients,
                            'id_doctors', p_id_doctors, 'fecha_hora', p_fecha_hora,
                            'fecha_horaf', p_fecha_horaf,
                            'id_tipo_appointment', p_id_tipo_appointment,
                            'first_time', p_first_time), p_ip);
END;
$$;
"""

# Elimina TODAS las sobrecargas existentes del procedimiento (cualquier firma),
# para que el CREATE no deje una versión vieja conviviendo con la nueva.
DROP_ALL_SP_INSERTAR_APPOINTMENT = r"""
DO $do$
DECLARE
    r RECORD;
BEGIN
    FOR r IN
        SELECT p.oid AS proc_oid
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname = 'sp_insertar_appointment'
          AND p.prokind = 'p'
    LOOP
        EXECUTE 'DROP PROCEDURE ' || CAST(r.proc_oid AS regprocedure);
    END LOOP;
END
$do$;
"""


V_APPOINTMENTS = r"""
CREATE OR REPLACE VIEW public.v_appointments AS
 SELECT a.id_appointments,
    a.fecha_hora,
    st.nom_estado,
    a.id_patients,
    p.ced_patients,
    (p.nom_patients::text || ' '::text) || p.ape_patients::text AS paciente,
    p.telefono AS telefono_paciente,
    a.id_doctors,
    (d.nom_doctors::text || ' '::text) || d.ape_doctors::text AS medico,
    es.id_espect,
    es.nom_espect,
    a.usu_creacion,
    a.fec_creacion,
    a.usu_actualizacion,
    a.fec_actualizacion,
    a.first_time,
    ta.nom_tipo_appointment,
    ta.logo,
    ta.path,
    a.fecha_horaf
   FROM appointments a
     JOIN patients p ON p.id_patients = a.id_patients
     JOIN doctors d ON d.id_doctors = a.id_doctors
     JOIN espect es ON es.id_espect = d.id_espect
     JOIN estados st ON st.id_estado = a.id_estado
     JOIN cli_tipo_appointment ta ON ta.id_tipo_appointment = a.tipo_appointment
"""

# OJO: el script original no traía nombre de vista; se asumió "v_appointments_hc".
# Cámbialo por el nombre real.
V_APPOINTMENTS_HC = r"""
CREATE OR REPLACE VIEW public.v_appointments_hc AS
 SELECT a.id_appointments,
    a.fecha_hora,
    st.nom_estado,
    a.id_patients,
    p.ced_patients,
    (p.nom_patients::text || ' '::text) || p.ape_patients::text AS paciente,
    p.telefono AS telefono_paciente,
    a.id_doctors,
    (d.nom_doctors::text || ' '::text) || d.ape_doctors::text AS medico,
    es.nom_espect,
    a.usu_creacion,
    a.fec_creacion,
    a.usu_actualizacion,
    a.fec_actualizacion,
    ta.nom_tipo_appointment,
    ta.id_tipo_appointment,
    vhc.det_hc_general,
    vhc.id_hc_detalle,
    a.fecha_horaf
   FROM appointments a
     JOIN patients p ON p.id_patients = a.id_patients
     JOIN doctors d ON d.id_doctors = a.id_doctors
     JOIN espect es ON es.id_espect = d.id_espect
     JOIN estados st ON st.id_estado = a.id_estado
     JOIN cli_tipo_appointment ta ON ta.id_tipo_appointment = a.tipo_appointment
     JOIN v_cli_hc_appointment vhc ON vhc.id_tipo_appointment = a.tipo_appointment
"""


def upgrade() -> None:
    # 1) Columna nueva (idempotente)
    op.execute("""
        ALTER TABLE IF EXISTS public.appointments
        ADD COLUMN IF NOT EXISTS fecha_horaf timestamp without time zone
    """)

    # 2) Procedimiento: borra versiones anteriores y crea la nueva
    op.execute(DROP_ALL_SP_INSERTAR_APPOINTMENT)
    op.execute(SP_INSERTAR_APPOINTMENT)

    # Preserve dependent views and grants; existing views may already have the column.
    for view_name, definition in (
        ("v_appointments", V_APPOINTMENTS),
        ("v_appointments_hc", V_APPOINTMENTS_HC),
    ):
        op.execute(f"""
            DO $view$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = '{view_name}'
                      AND column_name = 'fecha_horaf'
                ) THEN
                    EXECUTE $definition${definition}$definition$;
                END IF;
            END
            $view$
        """)


def downgrade() -> None:
    # 0) Las vistas dependen de fecha_horaf: deben eliminarse ANTES que la columna
    op.execute("DROP VIEW IF EXISTS public.v_appointments_hc")
    op.execute("DROP VIEW IF EXISTS public.v_appointments")
    # NOTA: aquí puedes recrear la versión anterior de las vistas (sin fecha_horaf).

    # 1) Elimina el procedimiento nuevo
    op.execute(DROP_ALL_SP_INSERTAR_APPOINTMENT)

    # NOTA: aquí puedes pegar el CREATE PROCEDURE de la versión anterior
    # (sin p_fecha_horaf) si quieres restaurarla al revertir.

    # 2) Elimina la columna
    op.execute("""
        ALTER TABLE IF EXISTS public.appointments
        DROP COLUMN IF EXISTS fecha_horaf
    """)