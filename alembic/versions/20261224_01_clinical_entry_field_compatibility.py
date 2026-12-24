"""Alinear clinical_entries y sp_insertar_clinical_entry con la migracion anterior.

Revision ID: 20261224_01
Revises: 20261223_01
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op


revision: str = "20261224_01"
down_revision: Union[str, None] = "20261223_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _drop_procedure(name: str) -> None:
    op.execute(f"""
        DO $do$
        DECLARE
            r RECORD;
        BEGIN
            FOR r IN
                SELECT p.oid AS proc_oid
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public'
                  AND p.prokind = 'p'
                  AND p.proname = '{name}'
            LOOP
                EXECUTE 'DROP PROCEDURE ' || CAST(r.proc_oid AS regprocedure);
            END LOOP;
        END
        $do$;
    """)


SP_INSERTAR_CLINICAL_ENTRY = r"""
CREATE OR REPLACE PROCEDURE public.sp_insertar_clinical_entry(
    INOUT p_id bigint,
    IN p_id_clinics integer,
    IN p_id_doctors integer,
    IN p_motivo_consulta text,
    IN p_enfermedad_actual text DEFAULT NULL::text,
    IN p_recomendaciones text DEFAULT NULL::text,
    IN p_plan text DEFAULT NULL::text,
    IN p_formulacion text DEFAULT NULL::text,
    IN p_notas text DEFAULT NULL::text,
    IN p_usuario integer DEFAULT NULL::integer,
    IN p_ip inet DEFAULT NULL::inet,
    IN p_peso double precision DEFAULT NULL::double precision,
    IN p_talle double precision DEFAULT NULL::double precision,
    IN p_id_hc_detalle integer DEFAULT NULL,
    IN p_derecho character(20) DEFAULT NULL,
    IN p_izquierdo character(20) DEFAULT NULL,
    IN p_id_entries_rectifica bigint DEFAULT NULL,
    IN p_det_izquierdo text DEFAULT NULL,
    IN p_det_derecho text DEFAULT NULL,
    IN p_detalle text DEFAULT NULL,
    IN p_id_appointments integer DEFAULT NULL,
    IN p_id_tipo_appointment integer DEFAULT NULL,
    IN p_pio_od double precision DEFAULT NULL::double precision,
    IN p_pio_oi double precision DEFAULT NULL::double precision
)
LANGUAGE 'plpgsql'
AS $BODY$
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
        enfermedad_actual, recomendaciones, plan, formulacion, notas, peso, talle,
        id_appointments, id_tipo_appointment, pio_od, pio_oi
    ) VALUES (
        p_id_clinics, p_id_doctors, p_id_entries_rectifica, p_motivo_consulta,
        p_enfermedad_actual, p_recomendaciones, p_plan, p_formulacion, p_notas,
        p_peso, p_talle, p_id_appointments, p_id_tipo_appointment, p_pio_od, p_pio_oi
    ) RETURNING id_entries INTO p_id;

    IF p_id_hc_detalle IS NOT NULL THEN
        INSERT INTO cli_hc_medida (
            id_hc_detalle, derecho, izquierdo, id_entries, det_izquierdo, det_derecho, detalle
        ) VALUES (
            p_id_hc_detalle, p_derecho, p_izquierdo, p_id,
            p_det_izquierdo, p_det_derecho, p_detalle
        );
    END IF;

    CALL sp_registrar_auditoria(
        p_usuario,
        'INSERT_CLINICAL_ENTRY',
        jsonb_build_object(
            'id_entries', p_id,
            'id_clinics', p_id_clinics,
            'id_doctors', p_id_doctors
        ),
        p_ip
    );
END;
$BODY$;
"""


def upgrade() -> None:
    op.execute("""
        DO $do$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'clinical_entries'
                  AND column_name = 'examen_fisico'
            ) THEN
                ALTER TABLE public.clinical_entries
                    RENAME COLUMN examen_fisico TO enfermedad_actual;
            END IF;
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'clinical_entries'
                  AND column_name = 'diagnostico'
            ) THEN
                ALTER TABLE public.clinical_entries
                    RENAME COLUMN diagnostico TO recomendaciones;
            END IF;
        END
        $do$;
    """)

    _drop_procedure("sp_insertar_clinical_entry")
    op.execute(SP_INSERTAR_CLINICAL_ENTRY)


def downgrade() -> None:
    # Esta revision solo corrige el contrato ya instalado por 20261223_01;
    # conservar el procedimiento compatible evita eliminar funcionalidad al revertir.
    pass
