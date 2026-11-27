"""Insert appointment context with the immutable clinical entry.

Revision ID: 20261126_02
Revises: 20261126_01
"""

from alembic import op


revision = "20261126_02"
down_revision = "20261126_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE PROCEDURE public.sp_insertar_clinical_entry(
            INOUT p_id bigint,
            IN p_id_clinics integer,
            IN p_id_doctors integer,
            IN p_motivo_consulta text,
            IN p_examen_fisico text,
            IN p_diagnostico text,
            IN p_plan text,
            IN p_formulacion text,
            IN p_notas text,
            IN p_usuario integer,
            IN p_ip inet,
            IN p_peso double precision,
            IN p_talle double precision,
            IN p_id_hc_detalle integer,
            IN p_derecho character(20),
            IN p_izquierdo character(20),
            IN p_id_entries_rectifica bigint,
            IN p_det_izquierdo text,
            IN p_det_derecho text,
            IN p_detalle text,
            IN p_id_appointments integer,
            IN p_id_tipo_appointment integer
        )
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM clinical_records WHERE id_clinic = p_id_clinics) THEN
                RAISE EXCEPTION 'La historia clínica % no existe', p_id_clinics USING ERRCODE = 'P0002';
            END IF;
            IF NOT EXISTS (SELECT 1 FROM doctors WHERE id_doctors = p_id_doctors AND activo) THEN
                RAISE EXCEPTION 'El médico % no existe o está inactivo', p_id_doctors USING ERRCODE = 'P0002';
            END IF;
            IF p_id_entries_rectifica IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM clinical_entries
                WHERE id_entries = p_id_entries_rectifica AND id_clinics = p_id_clinics
            ) THEN
                RAISE EXCEPTION 'La nota a rectificar % no pertenece a la historia %',
                    p_id_entries_rectifica, p_id_clinics USING ERRCODE = 'P0002';
            END IF;

            INSERT INTO clinical_entries (
                id_clinics, id_doctors, id_entries_rectifica, motivo_consulta,
                examen_fisico, diagnostico, plan, formulacion, notas, peso, talle,
                id_appointments, id_tipo_appointment
            ) VALUES (
                p_id_clinics, p_id_doctors, p_id_entries_rectifica, p_motivo_consulta,
                p_examen_fisico, p_diagnostico, p_plan, p_formulacion, p_notas, p_peso, p_talle,
                p_id_appointments, p_id_tipo_appointment
            ) RETURNING id_entries INTO p_id;

            IF p_id_hc_detalle IS NOT NULL THEN
                INSERT INTO cli_hc_medida (
                    id_hc_detalle, derecho, izquierdo, id_entries, det_izquierdo, det_derecho, detalle
                ) VALUES (
                    p_id_hc_detalle, p_derecho, p_izquierdo, p_id, p_det_izquierdo, p_det_derecho, p_detalle
                );
            END IF;

            CALL sp_registrar_auditoria(p_usuario, 'INSERT_CLINICAL_ENTRY',
                jsonb_build_object('id_entries', p_id, 'id_clinics', p_id_clinics,
                                   'id_doctors', p_id_doctors), p_ip);
        END;
        $$
    """)


def downgrade() -> None:
    op.execute("""
        DROP PROCEDURE public.sp_insertar_clinical_entry(
            bigint, integer, integer, text, text, text, text, text, text, integer, inet,
            double precision, double precision, integer, character, character, bigint,
            text, text, text, integer, integer
        )
    """)
