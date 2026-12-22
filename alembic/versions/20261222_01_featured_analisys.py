"""campos de auditoria en cli_hc_general y cli_hc_detalle, SPs crear/actualizar y vistas

Revision ID: 20261222_01
Revises: 20261217_01
Create Date: 2026-12-22 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261222_01"
down_revision: Union[str, None] = "20261217_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Elimina TODAS las sobrecargas de los 4 procedimientos (cualquier firma).
DROP_ALL_SP_CLI_HC = r"""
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
          AND p.proname = ANY (ARRAY[
              'sp_crear_cli_hc_general',
              'sp_actualizar_cli_hc_general',
              'sp_crear_cli_hc_detalle',
              'sp_actualizar_cli_hc_detalle'
          ])
    LOOP
        EXECUTE 'DROP PROCEDURE ' || CAST(r.proc_oid AS regprocedure);
    END LOOP;
END
$do$;
"""

# CAMBIOS vs. el script original:
#  - Se agrega p_ip INET DEFAULT NULL (el cuerpo usaba p_ip sin declararlo).
#  - En sp_crear_cli_hc_general se usa p_usu_creacion (el cuerpo usaba p_usuario, inexistente).
#  - En los INSERT, activo = COALESCE(p_activo, TRUE): la columna es NOT NULL y
#    un NULL explicito violaria la restriccion.
SP_CREAR_CLI_HC_GENERAL = r"""
CREATE OR REPLACE PROCEDURE public.sp_crear_cli_hc_general(
    INOUT p_idgeneral INTEGER,
    p_det_hcgeneral VARCHAR,
    p_id_espect INTEGER DEFAULT NULL,
    p_activo BOOLEAN DEFAULT NULL,
    p_usu_creacion INTEGER DEFAULT NULL,
    p_ip INET DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO cli_hc_general (det_hc_general, id_espect, activo, usu_creacion, fec_creacion)
    VALUES (trim(p_det_hcgeneral), p_id_espect, COALESCE(p_activo, TRUE), p_usu_creacion, now())
    RETURNING id_hc_general INTO p_idgeneral;

    CALL sp_registrar_auditoria(p_usu_creacion, 'CREATE_CLI_HC_GENERAL',
         jsonb_build_object('id_hc_general', p_idgeneral, 'det_hc_general', p_det_hcgeneral), p_ip);
END;
$$;
"""

SP_ACTUALIZAR_CLI_HC_GENERAL = r"""
CREATE OR REPLACE PROCEDURE public.sp_actualizar_cli_hc_general(
    IN p_idgeneral INTEGER,
    IN p_det_hcgeneral VARCHAR DEFAULT NULL,
    IN p_id_espect INTEGER DEFAULT NULL,
    IN p_activo BOOLEAN DEFAULT NULL,
    IN p_usu_modificacion INTEGER DEFAULT NULL,
    IN p_ip INET DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE cli_hc_general
       SET det_hc_general = COALESCE(trim(p_det_hcgeneral), det_hc_general),
           id_espect = COALESCE(p_id_espect, id_espect),
           activo = COALESCE(p_activo, activo),
           usu_modificacion = p_usu_modificacion,
           fec_modificacion = now()
     WHERE id_hc_general = p_idgeneral;

    CALL sp_registrar_auditoria(p_usu_modificacion, 'UPDATE_CLI_HC_GENERAL',
         jsonb_build_object('id_hc_general', p_idgeneral, 'det_hc_general', p_det_hcgeneral), p_ip);
END;
$$;
"""

SP_CREAR_CLI_HC_DETALLE = r"""
CREATE OR REPLACE PROCEDURE public.sp_crear_cli_hc_detalle(
    INOUT p_id_hc_detalle INTEGER,
    p_id_hc_general INTEGER,
    p_det_hc_general VARCHAR,
    p_usuario INTEGER DEFAULT NULL,
    p_activo BOOLEAN DEFAULT NULL,
    p_ip INET DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO cli_hc_detalle (id_hc_general, det_hc_general, usu_creacion, activo, fec_creacion)
    VALUES (p_id_hc_general, trim(p_det_hc_general), p_usuario, COALESCE(p_activo, TRUE), now())
    RETURNING id_hc_detalle INTO p_id_hc_detalle;

    CALL sp_registrar_auditoria(p_usuario, 'CREATE_CLI_HC_DETALLE',
         jsonb_build_object('id_hc_detalle', p_id_hc_detalle, 'id_hc_general', p_id_hc_general), p_ip);
END;
$$;
"""

SP_ACTUALIZAR_CLI_HC_DETALLE = r"""
CREATE OR REPLACE PROCEDURE public.sp_actualizar_cli_hc_detalle(
    IN p_id_hc_detalle INTEGER,
    IN p_id_hc_general INTEGER DEFAULT NULL,
    IN p_det_hc_general VARCHAR DEFAULT NULL,
    IN p_usuario INTEGER DEFAULT NULL,
    IN p_activo BOOLEAN DEFAULT NULL,
    IN p_ip INET DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE cli_hc_detalle
       SET id_hc_general = COALESCE(p_id_hc_general, id_hc_general),
           det_hc_general = COALESCE(trim(p_det_hc_general), det_hc_general),
           activo = COALESCE(p_activo, activo),
           usu_modificacion = p_usuario,
           fec_modificacion = now()
     WHERE id_hc_detalle = p_id_hc_detalle;

    CALL sp_registrar_auditoria(p_usuario, 'UPDATE_CLI_HC_DETALLE',
         jsonb_build_object('id_hc_detalle', p_id_hc_detalle, 'id_hc_general', p_id_hc_general), p_ip);
END;
$$;
"""

# CAMBIOS vs. el script original:
#  - Las vistas leian hg.id_hcgeneral / hg.det_hcgeneral, pero la tabla usa
#    id_hc_general / det_hc_general (asi lo usan los SP). Se leen las columnas
#    reales y se conservan los nombres de salida originales con alias.
#  - JOIN users -> LEFT JOIN: usu_creacion es nullable y las filas existentes
#    quedan con NULL, por lo que un JOIN interno las ocultaria.
V_CLI_HC_GENERAL = r"""
CREATE VIEW public.v_cli_hc_general AS
SELECT hg.id_hc_general AS id_hcgeneral,
       hg.det_hc_general AS det_hcgeneral,
       hg.activo,
       hg.usu_creacion,
       hg.fec_creacion,
       hg.usu_modificacion,
       hg.fec_modificacion,
       u.usuario AS usuario_creacion,
       u_mod.usuario AS usuario_modificacion
  FROM public.cli_hc_general hg
  LEFT JOIN public.users u ON u.id = hg.usu_creacion
  LEFT JOIN public.users u_mod ON u_mod.id = hg.usu_modificacion
"""

V_CLI_HC_DETALLE = r"""
CREATE VIEW public.v_cli_hc_detalle AS
SELECT hd.id_hc_detalle,
       hd.id_hc_general,
       hg.det_hc_general AS det_hcgeneral,
       hd.det_hc_general AS detalle_medida,
       hd.activo,
       hd.usu_creacion,
       hd.fec_creacion,
       hd.usu_modificacion,
       hd.fec_modificacion,
       u.usuario AS usuario_creacion,
       u_mod.usuario AS usuario_modificacion
  FROM public.cli_hc_detalle hd
  JOIN public.cli_hc_general hg ON hg.id_hc_general = hd.id_hc_general
  LEFT JOIN public.users u ON u.id = hd.usu_creacion
  LEFT JOIN public.users u_mod ON u_mod.id = hd.usu_modificacion
"""


def upgrade() -> None:
    # 1) Columnas de auditoría (idempotente)
    for tabla in ("cli_hc_general", "cli_hc_detalle"):
        op.execute(f"""
            ALTER TABLE IF EXISTS public.{tabla}
                ADD COLUMN IF NOT EXISTS activo boolean NOT NULL DEFAULT TRUE,
                ADD COLUMN IF NOT EXISTS usu_creacion integer,
                ADD COLUMN IF NOT EXISTS fec_creacion timestamp without time zone NOT NULL DEFAULT now(),
                ADD COLUMN IF NOT EXISTS usu_modificacion integer,
                ADD COLUMN IF NOT EXISTS fec_modificacion timestamp without time zone
        """)

    # 2) Procedimientos: borra versiones anteriores y crea las nuevas
    op.execute(DROP_ALL_SP_CLI_HC)
    op.execute(SP_CREAR_CLI_HC_GENERAL)
    op.execute(SP_ACTUALIZAR_CLI_HC_GENERAL)
    op.execute(SP_CREAR_CLI_HC_DETALLE)
    op.execute(SP_ACTUALIZAR_CLI_HC_DETALLE)

    # 3) Vistas (DROP + CREATE porque cambia el conjunto de columnas)
    op.execute("DROP VIEW IF EXISTS public.v_cli_hc_detalle")
    op.execute("DROP VIEW IF EXISTS public.v_cli_hc_general")
    op.execute(V_CLI_HC_GENERAL)
    op.execute(V_CLI_HC_DETALLE)


def downgrade() -> None:
    # 1) Las vistas dependen de las columnas: se eliminan primero
    op.execute("DROP VIEW IF EXISTS public.v_cli_hc_detalle")
    op.execute("DROP VIEW IF EXISTS public.v_cli_hc_general")
    # NOTA: aquí puedes recrear las versiones anteriores de las vistas.

    # 2) Elimina los procedimientos nuevos
    op.execute(DROP_ALL_SP_CLI_HC)
    # NOTA: aquí puedes recrear las versiones anteriores de los procedimientos.

    # 3) Elimina las columnas de auditoría
    for tabla in ("cli_hc_detalle", "cli_hc_general"):
        op.execute(f"""
            ALTER TABLE IF EXISTS public.{tabla}
                DROP COLUMN IF EXISTS fec_modificacion,
                DROP COLUMN IF EXISTS usu_modificacion,
                DROP COLUMN IF EXISTS fec_creacion,
                DROP COLUMN IF EXISTS usu_creacion,
                DROP COLUMN IF EXISTS activo
        """)