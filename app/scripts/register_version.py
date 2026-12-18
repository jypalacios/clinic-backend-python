#!/usr/bin/env python3
"""
Registra/consulta la versión desplegada en BD.

- Lee la versión actual del ambiente desde la VISTA public.vw_cli_app_version.
- Si el commit del repo cambió, inserta/actualiza la fila en public.cli_app_version.
- Registra el cambio en public.audit_logs con la versión anterior y la nueva.
- Versión del código: archivo VERSION del repo -> último tag git -> 0.0.0+<sha>.
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import psycopg

ENV_MAP = {
    "development": "development", "dev": "development", "develop": "development",
    "staging": "staging",
    "production": "production", "prod": "production",
}


def log(msg: str) -> None:
    print(f"[register_version] {msg}", flush=True)


def git(repo: Path, *args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return ""


def resolve_version(repo: Path, sha: str) -> str:
    vf = repo / "VERSION"
    if vf.is_file():
        v = vf.read_text().strip()
        if v:
            return v.lstrip("v")[:30]
    tag = git(repo, "describe", "--tags", "--abbrev=0")
    if tag:
        return tag.lstrip("v")[:30]
    return f"1.22.0+{sha[:7]}"


def connect():
    last = None
    for i in range(1, 31):
        try:
            return psycopg.connect(
                host=os.getenv("POSTGRES_HOST", "localhost"),
                port=os.getenv("POSTGRES_PORT", "5432"),
                dbname=os.getenv("POSTGRES_DB"),
                user=os.getenv("POSTGRES_USER"),
                password=os.getenv("POSTGRES_PASSWORD"),
                connect_timeout=5,
            )
        except psycopg.OperationalError as e:
            last = e
            log(f"BD no disponible (intento {i}/30), reintentando...")
            time.sleep(2)
    raise last


LATEST_SQL = """
    select version, commit_sha, deployed_by, deployed_at
    from public.vw_cli_app_version
    where environment = %s
    order by deployed_at desc, id desc
    limit 1
"""

UPSERT_SQL = """
    insert into public.cli_app_version (version, commit_sha, environment, deployed_by)
    values (%s, %s, %s, %s)
    on conflict (environment, version) do update
        set commit_sha  = excluded.commit_sha,
            deployed_by = excluded.deployed_by,
            deployed_at = now()
"""

AUDIT_SQL = """
    insert into public.audit_logs (accion, detalle)
    values (
        'APP_VERSION_CHANGED',
        jsonb_build_object(
            'environment', %s::text,
            'previous_version', %s::text,
            'previous_commit_sha', %s::text,
            'new_version', %s::text,
            'new_commit_sha', %s::text,
            'deployed_by', %s::text
        )
    )
"""


def main() -> int:
    repo = Path(os.getenv("REPO_DIR", "/app/repository"))
    env = ENV_MAP.get((os.getenv("APP_ENV") or "").strip().lower())
    if not env:
        log(f"APP_ENV inválido: {os.getenv('APP_ENV')!r}")
        return 1

    sha = git(repo, "rev-parse", "HEAD")
    if not sha:
        log("No se pudo leer el commit actual del repo.")
        return 1

    version = resolve_version(repo, sha)
    deployed_by = ((os.getenv("DEPLOYED_BY") or "").strip()
                   or f"entrypoint@{socket.gethostname()}")[:100]

    with connect() as conn:
        row = conn.execute(LATEST_SQL, (env,)).fetchone()
        if row:
            log(f"Vista [{env}] -> versión {row[0]} | commit {(row[1] or '')[:7]} | {row[3]}")
        else:
            log(f"Vista [{env}] sin registros previos.")

        if row and row[1] == sha:
            log("Mismo commit que el registrado: sin cambios.")
            return 0

        conn.execute(UPSERT_SQL, (version, sha, env, deployed_by))
        conn.execute(
            AUDIT_SQL,
            (
                env,
                row[0] if row else None,
                row[1] if row else None,
                version,
                sha,
                deployed_by,
            ),
        )
        row = conn.execute(LATEST_SQL, (env,)).fetchone()
        log(f"Registrado [{env}] -> versión {row[0]} | commit {(row[1] or '')[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())