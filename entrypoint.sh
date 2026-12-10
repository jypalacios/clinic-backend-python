#!/bin/sh
set -eu

REPO_DIR="${REPO_DIR:-/app/repository}"
SCRIPT_DIR="${SCRIPT_DIR:-/app/app/scripts}"
export REPO_DIR

echo "========================================"
echo " INICIANDO BACKEND PYTHON"
echo " Ambiente: ${APP_ENV:-?}"
echo "========================================"

# 1) Código: consulta la rama definida en .env (GITHUB_BRANCH) y actualiza rev
sh "${SCRIPT_DIR}/sync_repo.sh"

cd "${REPO_DIR}"

# 2) Dependencias del repo (instala en ~/.local, sin root)
if [ -f requirements.txt ]; then
    echo "[entrypoint] Instalando dependencias..."
    pip install --user --no-cache-dir -r requirements.txt
fi

# 3) Migraciones (crea tabla y vista de versión). RUN_MIGRATIONS=false para omitir.
if [ "${RUN_MIGRATIONS:-true}" = "true" ] && [ -f alembic.ini ]; then
    echo "[entrypoint] Ejecutando migraciones..."
    alembic upgrade head
fi

# 4) Registra la versión desplegada en BD (no fatal: no tumba la API si falla)
python "${SCRIPT_DIR}/register_version.py" \
    || echo "[entrypoint] ADVERTENCIA: no se pudo registrar la versión en BD."

# 5) API
echo "[entrypoint] Iniciando FastAPI..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${FASTAPI_PORT:-8090}"