"""job diario cierre de citas vencidas

Crea:
  - public.job_log
  - public.sp_cierre_citas_vencidas(p_usuario integer)
  - job de pg_cron 'job_citas_cierre_vencidas' (05:00 America/Bogota = 10:00 UTC)

Reglas (solo citas con fecha_hora < now()):
  - EN SALA DE ESPERA                                  -> ATENDIDA
  - PENDIENTE creada hace > 48 h (fec_creacion)        -> CANCELADA
  - PENDIENTE creada hace <= 48 h                      -> sin cambio
  - CONFIRMADA / PROGRAMADA / NO PRESENTADA            -> NO_ASISTIO
  - ATENDIDA / CANCELADA / NO_ASISTIO                  -> sin cambio

Historico de cambios:
  - No hay tabla de historico propia. El detalle de cada cita modificada
    (id, estado anterior, estado nuevo) se guarda en audit_log, dentro del
    jsonb 'cambios' que se envia a sp_registrar_auditoria.

Requisitos previos:
  - Debe existir public.sp_registrar_auditoria(integer, varchar, jsonb, inet)
  - pg_cron es opcional: si la extension no esta instalada, se omite la
    programacion y se muestra un aviso (programar con cron del SO).

Variables de entorno opcionales:
  - SISTEMA_USER_ID : id del usuario "SISTEMA" en public.users (default 1)

Revision ID: 20261215_0500
Revises: <REEMPLAZAR_POR_LA_REVISION_ANTERIOR>
Create Date: 2026-12-15
"""
import os

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "20261215_05"
down_revision = "20261209_01"  # revision anterior (alembic heads)
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------
JOB_NAME = "job_citas_cierre_vencidas"
OLD_JOB_NAME = "job_citas_cancelar_vencidas"      # version anterior (si existio)
CRON_SCHEDULE = "0 10 * * *"                      # 10:00 UTC = 05:00 Colombia (UTC-5)
SISTEMA_USER_ID = int(os.getenv("SISTEMA_USER_ID", "1"))

# En el downgrade, la tabla job_log se conserva por defecto para no perder
# trazabilidad. Poner True para eliminarla tambien.
DROP_TABLES_ON_DOWNGRADE = False


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------
SQL_CHECK_AUDIT_SP = r"""
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM   pg_proc p
        JOIN   pg_namespace n ON n.oid = p.pronamespace
        WHERE  n.nspname = 'public' AND p.proname = 'sp_registrar_auditoria'
    ) THEN
        RAISE EXCEPTION 'No existe public.sp_registrar_auditoria; crearla antes de esta migracion';
    END IF;
END
$$;
"""

SQL_JOB_LOG = r"""
CREATE TABLE IF NOT EXISTS public.job_log (
    id_log          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_name        text        NOT NULL,
    inicio          timestamptz NOT NULL DEFAULT now(),
    fin             timestamptz,
    filas_afectadas integer,
    estado          text        NOT NULL DEFAULT 'EJECUTANDO',  -- OK | ERROR | OMITIDO
    detalle         text
);
"""

SQL_JOB_LOG_IDX = r"""
CREATE INDEX IF NOT EXISTS ix_job_log_job_inicio
    ON public.job_log (job_name, inicio DESC);
"""

SQL_PROCEDURE = r"""
CREATE OR REPLACE PROCEDURE public.sp_cierre_citas_vencidas(p_usuario integer DEFAULT NULL)
LANGUAGE plpgsql
AS $proc$
DECLARE
    c_job             constant text := 'job_citas_cierre_vencidas';
    c_accion          constant text := 'JOB_CITAS_CIERRE_VENCIDAS';
    -- Estados "abiertos" que se evaluan (CANCELADA, ATENDIDA y NO_ASISTIO quedan fuera)
    v_nombres_origen  text[] := ARRAY['PENDIENTE','CONFIRMADA','EN SALA DE ESPERA',
                                      'PROGRAMADA','NO PRESENTADA'];
    v_estados_origen  integer[];
    v_id_pendiente    integer;
    v_id_sala         integer;
    v_id_atendida     integer;
    v_id_cancelada    integer;
    v_id_no_asistio   integer;
    v_ahora           timestamptz := now();
    v_limite_48h      timestamptz := now() - interval '48 hours';
    v_id_log          bigint;
    v_total           integer := 0;
    v_a_atendida      integer := 0;
    v_a_cancelada     integer := 0;
    v_a_no_asistio    integer := 0;
    v_cambios         jsonb;
BEGIN
    -- Evita ejecuciones simultaneas
    IF NOT pg_try_advisory_xact_lock(hashtext(c_job)) THEN
        INSERT INTO job_log (job_name, fin, estado, detalle)
        VALUES (c_job, now(), 'OMITIDO', 'Otra ejecucion en curso');
        RETURN;
    END IF;

    INSERT INTO job_log (job_name) VALUES (c_job) RETURNING id_log INTO v_id_log;

    BEGIN
        -- Resolver IDs por nombre
        SELECT max(id_estado) FILTER (WHERE nom_estado = 'PENDIENTE'),
               max(id_estado) FILTER (WHERE nom_estado = 'EN SALA DE ESPERA'),
               max(id_estado) FILTER (WHERE nom_estado = 'ATENDIDA'),
               max(id_estado) FILTER (WHERE nom_estado = 'CANCELADA'),
               max(id_estado) FILTER (WHERE nom_estado = 'NO_ASISTIO'),
               array_agg(id_estado) FILTER (WHERE nom_estado = ANY (v_nombres_origen))
        INTO   v_id_pendiente, v_id_sala, v_id_atendida,
               v_id_cancelada, v_id_no_asistio, v_estados_origen
        FROM   estados
        WHERE  proceso = 'citas';

        IF v_id_pendiente IS NULL OR v_id_sala IS NULL OR v_id_atendida IS NULL
           OR v_id_cancelada IS NULL OR v_id_no_asistio IS NULL
           OR v_estados_origen IS NULL THEN
            RAISE EXCEPTION 'No se pudieron resolver los estados de citas en la tabla estados';
        END IF;

        WITH candidatas AS (
            SELECT a.id_appointments,
                   a.id_estado AS estado_anterior,
                   CASE
                       WHEN a.id_estado = v_id_sala      THEN v_id_atendida
                       WHEN a.id_estado = v_id_pendiente THEN v_id_cancelada   -- ya filtrada por 48 h abajo
                       ELSE v_id_no_asistio
                   END AS estado_nuevo
            FROM   appointments a
            WHERE  a.id_estado = ANY (v_estados_origen)
              AND  a.fecha_hora < v_ahora                         -- solo citas pasadas
              AND  (a.id_estado <> v_id_pendiente
                    OR a.fec_creacion < v_limite_48h)             -- PENDIENTE: solo si creada hace > 48 h
              AND  a.id_appointments IN (
                       SELECT v.id_appointments
                       FROM   v_appointments v                    -- consulta sobre la vista
                       WHERE  v.nom_estado = ANY (v_nombres_origen)
                         AND  v.fecha_hora < v_ahora)
            FOR UPDATE OF a SKIP LOCKED
        ),
        upd AS (
            UPDATE appointments a
            SET    id_estado         = c.estado_nuevo,
                   fec_actualizacion = now(),
                   usu_actualizacion = p_usuario
            FROM   candidatas c
            WHERE  a.id_appointments = c.id_appointments
            RETURNING a.id_appointments, c.estado_anterior, c.estado_nuevo
        )
        SELECT count(*),
               count(*) FILTER (WHERE estado_nuevo = v_id_atendida),
               count(*) FILTER (WHERE estado_nuevo = v_id_cancelada),
               count(*) FILTER (WHERE estado_nuevo = v_id_no_asistio),
               COALESCE(jsonb_agg(jsonb_build_object(
                            'id_appointments',    id_appointments,
                            'estado_anterior',    estado_anterior,
                            'estado_nuevo',       estado_nuevo)
                        ORDER BY id_appointments), '[]'::jsonb)
        INTO   v_total, v_a_atendida, v_a_cancelada, v_a_no_asistio, v_cambios
        FROM   upd;

        UPDATE job_log
        SET    fin = now(), filas_afectadas = v_total, estado = 'OK',
               detalle = format('Corte: %s | ATENDIDA: %s | CANCELADA: %s | NO_ASISTIO: %s',
                                v_ahora, v_a_atendida, v_a_cancelada, v_a_no_asistio)
        WHERE  id_log = v_id_log;

        -- Confirmacion en audit_log (si falla, todo lo anterior se revierte)
        CALL public.sp_registrar_auditoria(
            p_usuario,
            c_accion,
            jsonb_build_object(
                'job',               c_job,
                'id_log',            v_id_log,
                'estado',            'OK',
                'fecha_corte',       v_ahora,
                'zona_horaria',      'America/Bogota',
                'total_afectadas',   v_total,
                'a_atendida',        v_a_atendida,
                'a_cancelada',       v_a_cancelada,
                'a_no_asistio',      v_a_no_asistio,
                'cambios',           v_cambios),
            NULL::inet);

    EXCEPTION WHEN OTHERS THEN
        -- El subbloque revirtio los UPDATE; se deja constancia del error
        UPDATE job_log
        SET    fin = now(), estado = 'ERROR', filas_afectadas = 0, detalle = SQLERRM
        WHERE  id_log = v_id_log;

        BEGIN
            CALL public.sp_registrar_auditoria(
                p_usuario,
                c_accion,
                jsonb_build_object('job', c_job, 'id_log', v_id_log,
                                   'estado', 'ERROR', 'error', SQLERRM),
                NULL::inet);
        EXCEPTION WHEN OTHERS THEN
            NULL;  -- si la auditoria tambien falla, queda el registro en job_log
        END;

        RAISE WARNING 'Fallo en %: %', c_job, SQLERRM;
    END;
END;
$proc$;
"""

# Programacion en pg_cron (se omite si la extension no esta instalada).
# Marcadores: __JOB__, __OLD_JOB__, __SCHEDULE__, __USER__
SQL_SCHEDULE = r"""
DO $do$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        -- Elimina el job de la version anterior si existia
        IF EXISTS (SELECT 1 FROM cron.job WHERE jobname = '__OLD_JOB__') THEN
            PERFORM cron.unschedule('__OLD_JOB__');
        END IF;
        -- cron.schedule con el mismo nombre actualiza el job existente
        PERFORM cron.schedule_in_database(
            '__JOB__',
            '__SCHEDULE__',
            'CALL public.sp_cierre_citas_vencidas(__USER__)',
            current_database());
    ELSE
        RAISE NOTICE 'pg_cron no esta instalada: programar manualmente (05:00 America/Bogota)';
    END IF;
END
$do$;
"""

SQL_UNSCHEDULE = r"""
DO $do$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        IF EXISTS (SELECT 1 FROM cron.job WHERE jobname = '__JOB__') THEN
            PERFORM cron.unschedule('__JOB__');
        END IF;
    END IF;
END
$do$;
"""


def _render(sql: str) -> str:
    return (
        sql.replace("__JOB__", JOB_NAME)
        .replace("__OLD_JOB__", OLD_JOB_NAME)
        .replace("__SCHEDULE__", CRON_SCHEDULE)
        .replace("__USER__", str(SISTEMA_USER_ID))
    )


def _exec(sql: str) -> None:
    # sa.text() escapa correctamente los '%' y los '::' del SQL
    op.execute(sa.text(sql))


# ---------------------------------------------------------------------------
# Alembic
# ---------------------------------------------------------------------------
def upgrade() -> None:
    _exec(SQL_CHECK_AUDIT_SP)
    _exec(SQL_JOB_LOG)
    _exec(SQL_JOB_LOG_IDX)
    _exec(SQL_PROCEDURE)
    _exec(_render(SQL_SCHEDULE))


def downgrade() -> None:
    _exec(_render(SQL_UNSCHEDULE))
    _exec("DROP PROCEDURE IF EXISTS public.sp_cierre_citas_vencidas(integer);")

    if DROP_TABLES_ON_DOWNGRADE:
        _exec("DROP TABLE IF EXISTS public.job_log;")