"""agregar pio_od/pio_oi a clinical_entries, actualizar sp_insertar_clinical_entry y v_clinical_entries

Revision ID: 20261217_01
Revises: 20261215_02
Create Date: 2026-12-17 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision = "20261217_01"
down_revision: "20261215_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Elimina TODAS las sobrecargas existentes del procedimiento (cualquier firma),
# para no dejar versiones viejas conviviendo con la nueva.
DROP_ALL_SP_INSERTAR_CLINICAL_ENTRY = r"""
DO $do$
DECLARE
    r RECORD;
BEGIN
    FOR r IN
        SELECT p.oid AS proc_oid
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname = 'sp_insertar_clinical_entry'
          AND p.prokind = 'p'
    LOOP
        EXECUTE 'DROP PROCEDURE ' || CAST(r.proc_oid AS regprocedure);
    END LOOP;
END
$do$;
"""

SP_INSERTAR_CLINICAL_ENTRY = r"""
CREATE OR REPLACE PROCEDURE public.sp_insertar_clinical_entry(
    INOUT p_id bigint,
    IN p_id_clinics integer,
    IN p_id_doctors integer,
    IN p_motivo_consulta text,
    IN p_examen_fisico text DEFAULT NULL::text,
    IN p_diagnostico text DEFAULT NULL::text,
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
        RAISE EXCEPTION 'El médico % no existe o está inactivo', p_id_doctors
            USING ERRCODE = 'P0002';
    END IF;

    IF p_id_entries_rectifica IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM clinical_entries
        WHERE id_entries = p_id_entries_rectifica AND id_clinics = p_id_clinics) THEN
        RAISE EXCEPTION 'La nota a rectificar % no pertenece a la historia %',
            p_id_entries_rectifica, p_id_clinics USING ERRCODE = 'P0002';
    END IF;

    INSERT INTO clinical_entries (id_clinics, id_doctors, id_entries_rectifica, motivo_consulta,
                                  examen_fisico, diagnostico, plan, formulacion, notas, peso, talle,
                                  id_appointments, id_tipo_appointment, pio_od, pio_oi)
    VALUES (p_id_clinics, p_id_doctors, p_id_entries_rectifica, p_motivo_consulta,
            p_examen_fisico, p_diagnostico, p_plan, p_formulacion, p_notas, p_peso, p_talle,
            p_id_appointments, p_id_tipo_appointment, p_pio_od, p_pio_oi)
    RETURNING id_entries INTO p_id;

    IF p_id_hc_detalle IS NOT NULL THEN
        INSERT INTO cli_hc_medida (id_hc_detalle, derecho, izquierdo, id_entries, det_izquierdo, det_derecho, detalle)
        VALUES (p_id_hc_detalle, p_derecho, p_izquierdo, p_id, p_det_izquierdo, p_det_derecho, p_detalle);
    END IF;

    CALL sp_registrar_auditoria(p_usuario, 'INSERT_CLINICAL_ENTRY',
         jsonb_build_object('id_entries', p_id, 'id_clinics', p_id_clinics,
                            'id_doctors', p_id_doctors), p_ip);
END;
$BODY$;
"""

V_CLINICAL_ENTRIES = r"""
CREATE VIEW public.v_clinical_entries AS
SELECT ce.id_entries,
    ce.id_clinics,
    cr.id_patients,
    p.ced_patients,
    (p.nom_patients::text || ' '::text) || p.ape_patients::text AS paciente,
    ce.id_doctors,
    (d.nom_doctors::text || ' '::text) || d.ape_doctors::text AS medico,
    es.nom_espect,
    cr.id_doctors AS id_medico_tratante,
    ce.fec_entrada,
    ce.motivo_consulta,
    ce.examen_fisico,
    ce.diagnostico AS diagnostico_texto,
    ce.plan,
    ce.formulacion,
    ce.notas,
    ce.peso,
    ce.talle,
    dg.codigo,
    dg.titulo AS diagnostico,
    ce.id_entries_rectifica,
    hm.id_hc_medida,
    hm.id_hc_detalle,
    hd.det_hc_general AS detalle_medida,
    hm.derecho,
    hm.izquierdo,
    hm.det_izquierdo,
    hm.det_derecho,
    hm.detalle,
    ce.pio_od,
    ce.pio_oi
   FROM clinical_entries ce
     JOIN clinical_records cr ON cr.id_clinic = ce.id_clinics
     JOIN patients p ON p.id_patients = cr.id_patients
     JOIN doctors d ON d.id_doctors = ce.id_doctors
     JOIN espect es ON es.id_espect = d.id_espect
     LEFT JOIN cli_diag_hc dh ON dh.id_entries = ce.id_entries
     LEFT JOIN cli_diagnoses dg ON dg.id_diag = dh.id_diag
     LEFT JOIN cli_hc_medida hm ON hm.id_entries = ce.id_entries
     LEFT JOIN cli_hc_detalle hd ON hd.id_hc_detalle = hm.id_hc_detalle
"""

SP_INSERTAR_CLINICAL_ENTRY_WITHOUT_PIO = r"""
CREATE OR REPLACE PROCEDURE public.sp_insertar_clinical_entry(
    INOUT p_id bigint,
    IN p_id_clinics integer,
    IN p_id_doctors integer,
    IN p_motivo_consulta text,
    IN p_examen_fisico text DEFAULT NULL::text,
    IN p_diagnostico text DEFAULT NULL::text,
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
    IN p_id_tipo_appointment integer DEFAULT NULL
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
        id_clinics, id_doctors, id_entries_rectifica, motivo_consulta, examen_fisico,
        diagnostico, plan, formulacion, notas, peso, talle, id_appointments, id_tipo_appointment
    ) VALUES (
        p_id_clinics, p_id_doctors, p_id_entries_rectifica, p_motivo_consulta, p_examen_fisico,
        p_diagnostico, p_plan, p_formulacion, p_notas, p_peso, p_talle,
        p_id_appointments, p_id_tipo_appointment
    ) RETURNING id_entries INTO p_id;
    IF p_id_hc_detalle IS NOT NULL THEN
        INSERT INTO cli_hc_medida (id_hc_detalle, derecho, izquierdo, id_entries, det_izquierdo, det_derecho, detalle)
        VALUES (p_id_hc_detalle, p_derecho, p_izquierdo, p_id, p_det_izquierdo, p_det_derecho, p_detalle);
    END IF;
    CALL sp_registrar_auditoria(p_usuario, 'INSERT_CLINICAL_ENTRY',
        jsonb_build_object('id_entries', p_id, 'id_clinics', p_id_clinics,
                           'id_doctors', p_id_doctors), p_ip);
END;
$BODY$;
"""

V_CLINICAL_ENTRIES_WITHOUT_PIO = r"""
CREATE VIEW public.v_clinical_entries AS
SELECT ce.id_entries, ce.id_clinics, cr.id_patients,
    p.ced_patients,
    (p.nom_patients::text || ' '::text) || p.ape_patients::text AS paciente,
    ce.id_doctors,
    (d.nom_doctors::text || ' '::text) || d.ape_doctors::text AS medico,
    es.nom_espect, cr.id_doctors AS id_medico_tratante, ce.fec_entrada,
    ce.motivo_consulta, ce.examen_fisico, ce.diagnostico AS diagnostico_texto,
    ce.plan, ce.formulacion, ce.notas, ce.peso, ce.talle,
    dg.codigo, dg.titulo AS diagnostico, ce.id_entries_rectifica,
    hm.id_hc_medida, hm.id_hc_detalle, hd.det_hc_general AS detalle_medida,
    hm.derecho, hm.izquierdo, hm.det_izquierdo, hm.det_derecho, hm.detalle
FROM clinical_entries ce
JOIN clinical_records cr ON cr.id_clinic = ce.id_clinics
JOIN patients p ON p.id_patients = cr.id_patients
JOIN doctors d ON d.id_doctors = ce.id_doctors
JOIN espect es ON es.id_espect = d.id_espect
LEFT JOIN cli_diag_hc dh ON dh.id_entries = ce.id_entries
LEFT JOIN cli_diagnoses dg ON dg.id_diag = dh.id_diag
LEFT JOIN cli_hc_medida hm ON hm.id_entries = ce.id_entries
LEFT JOIN cli_hc_detalle hd ON hd.id_hc_detalle = hm.id_hc_detalle
"""


def upgrade() -> None:
    # 1) Columnas nuevas (idempotente)
    op.execute("""
        ALTER TABLE IF EXISTS public.clinical_entries
            ADD COLUMN IF NOT EXISTS pio_od double precision,
            ADD COLUMN IF NOT EXISTS pio_oi double precision
    """)

    # 2) Procedimiento: borra versiones anteriores y crea la nueva
    op.execute(DROP_ALL_SP_INSERTAR_CLINICAL_ENTRY)
    op.execute(SP_INSERTAR_CLINICAL_ENTRY)

    # 3) Vista (DROP + CREATE porque cambia el conjunto de columnas)
    op.execute("DROP VIEW IF EXISTS public.v_clinical_entries")
    op.execute(V_CLINICAL_ENTRIES)


def downgrade() -> None:
    # 1) La vista depende de pio_od/pio_oi: se elimina antes que las columnas
    op.execute("DROP VIEW IF EXISTS public.v_clinical_entries")
    op.execute(V_CLINICAL_ENTRIES_WITHOUT_PIO)
    # 2) Restaura el procedimiento anterior
    op.execute(DROP_ALL_SP_INSERTAR_CLINICAL_ENTRY)
    op.execute(SP_INSERTAR_CLINICAL_ENTRY_WITHOUT_PIO)
    # 3) Elimina las columnas
    op.execute("""
        ALTER TABLE IF EXISTS public.clinical_entries
            DROP COLUMN IF EXISTS pio_oi,
            DROP COLUMN IF EXISTS pio_od
    """)