"""Schedule appointments using their first-time duration.

Revision ID: 20261204_02
Revises: 20261204_01
"""

from alembic import op


revision = "20261204_02"
down_revision = "20261204_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE public.appointments IN ACCESS EXCLUSIVE MODE")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        UPDATE public.appointments
        SET fecha_horaf = (fecha_hora AT TIME ZONE 'UTC')
            + CASE WHEN first_time IS TRUE THEN interval '20 minutes'
                   ELSE interval '10 minutes' END
    """)
    op.execute("""
        DO $check$
        DECLARE
            cancelled_id integer;
            absent_id integer;
            conflict record;
        BEGIN
            SELECT id_estado INTO STRICT cancelled_id FROM public.estados
            WHERE nom_estado = 'CANCELADA';
            SELECT id_estado INTO STRICT absent_id FROM public.estados
            WHERE nom_estado = 'NO_ASISTIO';

            SELECT a.id_appointments AS first_id, b.id_appointments AS second_id
            INTO conflict
            FROM public.appointments a
            JOIN public.appointments b
              ON a.id_doctors = b.id_doctors AND a.id_appointments < b.id_appointments
             AND a.fecha_hora < (b.fecha_horaf AT TIME ZONE 'UTC')
             AND b.fecha_hora < (a.fecha_horaf AT TIME ZONE 'UTC')
            WHERE a.id_estado NOT IN (cancelled_id, absent_id)
              AND b.id_estado NOT IN (cancelled_id, absent_id)
            LIMIT 1;
            IF FOUND THEN
                RAISE EXCEPTION 'Existen citas solapadas: % y %. Corrija los cruces antes de migrar.',
                    conflict.first_id, conflict.second_id;
            END IF;

            EXECUTE format(
                'ALTER TABLE public.appointments ADD CONSTRAINT ex_appointments_doctor_schedule '
                'EXCLUDE USING gist (id_doctors WITH =, '
                'tstzrange(fecha_hora, fecha_horaf AT TIME ZONE ''UTC'', ''[)'') WITH &&) '
                'WHERE (id_estado NOT IN (%s, %s))',
                cancelled_id, absent_id
            );
        END
        $check$
    """)
    op.execute("DROP INDEX IF EXISTS public.ux_appointments_doctor_hora")
    op.execute("ALTER TABLE public.appointments ALTER COLUMN fecha_horaf SET NOT NULL")
    op.execute("""
        CREATE FUNCTION public.set_appointment_end() RETURNS trigger
        LANGUAGE plpgsql AS $body$
        BEGIN
            NEW.fecha_horaf := (NEW.fecha_hora AT TIME ZONE 'UTC')
                + CASE WHEN NEW.first_time IS TRUE THEN interval '20 minutes'
                       ELSE interval '10 minutes' END;
            RETURN NEW;
        END
        $body$
    """)
    op.execute("""
        CREATE TRIGGER set_appointment_end
        BEFORE INSERT OR UPDATE OF fecha_hora, fecha_horaf, first_time
        ON public.appointments
        FOR EACH ROW EXECUTE FUNCTION public.set_appointment_end()
    """)
    op.execute("""
        CREATE OR REPLACE PROCEDURE public.sp_insertar_appointment(
            INOUT p_id integer,
            p_id_patients integer,
            p_id_doctors integer,
            p_fecha_hora timestamptz,
            p_fecha_horaf timestamptz,
            p_estado varchar DEFAULT 'PROGRAMADA',
            p_usu_creacion integer DEFAULT NULL,
            p_ip inet DEFAULT NULL,
            p_id_tipo_appointment integer DEFAULT NULL,
            p_first_time boolean DEFAULT NULL
        )
        LANGUAGE plpgsql AS $body$
        DECLARE
            v_id_estado integer;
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
            INSERT INTO appointments (
                id_patients, id_doctors, fecha_hora, fecha_horaf, id_estado,
                usu_creacion, tipo_appointment, first_time
            ) VALUES (
                p_id_patients, p_id_doctors, p_fecha_hora, p_fecha_horaf, v_id_estado,
                p_usu_creacion, p_id_tipo_appointment, p_first_time
            ) RETURNING id_appointments, fecha_horaf AT TIME ZONE 'UTC'
                INTO p_id, p_fecha_horaf;
            CALL sp_registrar_auditoria(p_usu_creacion, 'INSERT_APPOINTMENT',
                jsonb_build_object('id_appointments', p_id, 'id_patients', p_id_patients,
                    'id_doctors', p_id_doctors, 'fecha_hora', p_fecha_hora,
                    'fecha_horaf', p_fecha_horaf, 'id_tipo_appointment', p_id_tipo_appointment,
                    'first_time', p_first_time), p_ip);
        END
        $body$
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS set_appointment_end ON public.appointments")
    op.execute("DROP FUNCTION IF EXISTS public.set_appointment_end()")
    op.execute("ALTER TABLE public.appointments DROP CONSTRAINT ex_appointments_doctor_schedule")
    op.execute("ALTER TABLE public.appointments ALTER COLUMN fecha_horaf DROP NOT NULL")
    op.execute("""
        CREATE UNIQUE INDEX ux_appointments_doctor_hora
        ON public.appointments (id_doctors, fecha_hora)
        WHERE id_estado NOT IN (4, 5)
    """)
