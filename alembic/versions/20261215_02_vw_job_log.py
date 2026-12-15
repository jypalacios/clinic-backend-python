"""vista v_job_log

Crea public.v_job_log sobre public.job_log, con:
  - fechas de inicio/fin en hora Colombia (America/Bogota)
  - duracion de la ejecucion (interval y segundos)
  - indicador de ultima ejecucion por job
  - indicador de ejecucion exitosa

Revision ID: 20261215_0510
Revises: 20261215_0500
Create Date: 2026-12-15
"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "20261215_06"
down_revision = "20261215_05"   # migracion que crea public.job_log
branch_labels = None
depends_on = None


SQL_VIEW = r"""
CREATE OR REPLACE VIEW public.v_job_log AS
SELECT jl.id_log,
       jl.job_name,
       jl.inicio,
       jl.fin,
       (jl.inicio AT TIME ZONE 'America/Bogota') AS inicio_bogota,
       (jl.fin    AT TIME ZONE 'America/Bogota') AS fin_bogota,
       (jl.fin - jl.inicio)                      AS duracion,
       round(EXTRACT(EPOCH FROM (jl.fin - jl.inicio))::numeric, 3) AS duracion_seg,
       jl.filas_afectadas,
       jl.estado,
       (jl.estado = 'OK')                        AS exitoso,
       jl.detalle,
       (row_number() OVER (PARTITION BY jl.job_name
                           ORDER BY jl.inicio DESC, jl.id_log DESC) = 1) AS es_ultima_ejecucion
FROM   public.job_log jl;
"""

SQL_COMMENT = r"""
COMMENT ON VIEW public.v_job_log IS
    'Historial de ejecucion de jobs programados (job_log) con fechas en hora Bogota y duracion';
"""


def _exec(sql: str) -> None:
    # sa.text() escapa correctamente los '%' y los '::' del SQL
    op.execute(sa.text(sql))


def upgrade() -> None:
    _exec(SQL_VIEW)
    _exec(SQL_COMMENT)


def downgrade() -> None:
    _exec("DROP VIEW IF EXISTS public.v_job_log;")