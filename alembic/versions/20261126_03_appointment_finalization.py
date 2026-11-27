"""Install the appointment finalization procedure when missing.

Revision ID: 20261126_03
Revises: 20261126_02
"""

from alembic import op


revision = "20261126_03"
down_revision = "20261126_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $migration$
        BEGIN
            IF to_regprocedure(
                'public.sp_actualizar_appointment_finaliza(integer,timestamptz,integer,inet)'
            ) IS NULL THEN
                EXECUTE $procedure$
                    CREATE PROCEDURE public.sp_actualizar_appointment_finaliza(
                        p_id integer,
                        p_fec_finaliza timestamptz DEFAULT now(),
                        p_usu_actualizacion integer DEFAULT NULL,
                        p_ip inet DEFAULT NULL
                    )
                    LANGUAGE plpgsql AS $body$
                    DECLARE
                        v_estado_actual varchar;
                        v_fec_ingreso timestamptz;
                    BEGIN
                        SELECT e.nom_estado, a.fec_ingreso INTO v_estado_actual, v_fec_ingreso
                        FROM appointments a
                        LEFT JOIN estados e ON e.id_estado = a.id_estado
                        WHERE a.id_appointments = p_id;
                        IF NOT FOUND THEN
                            RAISE EXCEPTION 'La cita % no existe', p_id USING ERRCODE = 'P0002';
                        END IF;
                        IF v_estado_actual IN ('CANCELADA', 'NO_ASISTIO') THEN
                            RAISE EXCEPTION 'La cita % está en estado % y no puede finalizarse',
                                p_id, v_estado_actual USING ERRCODE = 'restrict_violation';
                        END IF;
                        IF v_fec_ingreso IS NOT NULL AND p_fec_finaliza < v_fec_ingreso THEN
                            RAISE EXCEPTION 'La fecha de finalización no puede ser anterior a la fecha de ingreso'
                                USING ERRCODE = 'check_violation';
                        END IF;
                        UPDATE appointments
                        SET fec_finaliza = p_fec_finaliza,
                            usu_actualizacion = p_usu_actualizacion,
                            fec_actualizacion = now()
                        WHERE id_appointments = p_id;
                        CALL sp_registrar_auditoria(p_usu_actualizacion, 'FINALIZE_APPOINTMENT',
                            jsonb_build_object('id_appointments', p_id, 'fec_finaliza', p_fec_finaliza), p_ip);
                    END;
                    $body$
                $procedure$;
            END IF;
        END
        $migration$
    """)


def downgrade() -> None:
    # The procedure may have existed before this migration; leave it intact.
    pass
