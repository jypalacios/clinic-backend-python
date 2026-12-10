#!/bin/bash
# Inicio ordenado de contenedores, esperando a que cada uno esté listo
# Uso: sudo /home/palave/scripts/inicio.sh

LOG_DIR=/var/log/containers
LOG="$LOG_DIR/turnon.log"
mkdir -p "$LOG_DIR"

# formato: nombre:segundos_máximos_de_espera
# Si el contenedor tiene healthcheck, espera a "healthy";
# si no lo tiene, espera a que esté "running".
CONTENEDORES=(
  "postgres_dev1:180"
  "clinica_backend:120"
  "clinica_frontend:90"
  "clinica_ngrok:30"
)

#DISCO=/mnt/disco   # punto de montaje requerido (quita la comprobación si no lo usas)

log() { echo "$(date '+%F %T') - $1" | tee -a "$LOG"; }

# Evita ejecuciones simultáneas
exec 9>/var/lock/turnon.lock
flock -n 9 || { log "Ya hay un inicio en curso, saliendo"; exit 1; }

log "===== Inicio ordenado de contenedores ====="

# 1. Esperar a Docker
for i in $(seq 1 30); do
  docker info >/dev/null 2>&1 && break
  sleep 2
done
docker info >/dev/null 2>&1 || { log "ERROR: Docker no responde"; exit 1; }

# 2. Verificar que el disco esté montado (evita crear datos vacíos en la microSD)
#if [ -n "$DISCO" ] && ! mountpoint -q "$DISCO"; then
#  log "ERROR: $DISCO no está montado. Abortando para proteger los datos."
#  exit 1
#fi

# 3. Función de espera
esperar() {
  local nombre="$1" max="$2" t=0 estado
  while [ "$t" -lt "$max" ]; do
    tiene_hc=$(docker inspect -f '{{if .State.Health}}si{{else}}no{{end}}' "$nombre" 2>/dev/null)
    if [ "$tiene_hc" = "si" ]; then
      estado=$(docker inspect -f '{{.State.Health.Status}}' "$nombre")
      [ "$estado" = "healthy" ] && return 0
    else
      estado=$(docker inspect -f '{{.State.Status}}' "$nombre")
      # sin healthcheck: se da por listo tras 5 s en ejecución
      if [ "$estado" = "running" ] && [ "$t" -ge 5 ]; then return 0; fi
    fi
    # Si el contenedor murió, no tiene sentido seguir esperando
    if [ "$(docker inspect -f '{{.State.Status}}' "$nombre")" = "exited" ]; then
      return 2
    fi
    sleep 3; t=$((t+3))
  done
  return 1
}

# 4. Arranque en secuencia
for item in "${CONTENEDORES[@]}"; do
  nombre="${item%%:*}"
  espera="${item##*:}"

  if ! docker inspect "$nombre" >/dev/null 2>&1; then
    log "ERROR: el contenedor $nombre no existe"
    exit 1
  fi

  if [ "$(docker inspect -f '{{.State.Running}}' "$nombre")" = "true" ]; then
    log "$nombre ya estaba en ejecución"
  else
    log "Iniciando $nombre..."
    docker start "$nombre" >> "$LOG" 2>&1 || { log "ERROR: no se pudo iniciar $nombre"; exit 1; }
  fi

  esperar "$nombre" "$espera"
  case $? in
    0) log "OK: $nombre listo" ;;
    1) log "ERROR: $nombre no estuvo listo en ${espera}s"; docker logs --tail 20 "$nombre" >> "$LOG" 2>&1; exit 1 ;;
    2) log "ERROR: $nombre se detuvo al arrancar"; docker logs --tail 20 "$nombre" >> "$LOG" 2>&1; exit 1 ;;
  esac
done

log "===== Todos los contenedores iniciados ====="
docker ps --format "table {{.Names}}\t{{.Status}}" | tee -a "$LOG"