#!/usr/bin/env bash
# Laboratorio sin red. Un único motor a la vez y solo datos efímeros del laboratorio.
set -euo pipefail
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
id=""
cerrar_motor() {
  if [[ -n "$id" ]]; then
    docker rm -fv "$id" >/dev/null
    id=""
  fi
}
limpiar_laboratorio() {
  cerrar_motor
  rm -r -- "$tmp"
}
trap limpiar_laboratorio EXIT
imagen() {
  awk -v prefijo="$1" '$1=="image:" && index($2,prefijo)==1 {print $2; exit}' "$2"
}
arrancar_motor() {
  id=$(docker run --network none --memory=768m -d "$@")
}
esperar_motor() {
  for _ in {1..30}; do
    if docker exec "$id" "$@" >/dev/null 2>&1; then return; fi
    sleep 1
  done
  echo "El motor de laboratorio no respondió" >&2
  exit 1
}
comprobar() {
  python3 -B propuestas/servicios.py "$1" --directorio "$tmp"
  grep -q '^homelab_app_read_success.* 1$' "$tmp/app-$1.prom"
  grep -q "^homelab_app_$2{" "$tmp/app-$1.prom"
  echo "$1: $(grep -c '^homelab_app_' "$tmp/app-$1.prom") series"
}
# El acceso por socket es local al contenedor. La clave aleatoria nunca se registra.
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
arrancar_motor -e POSTGRES_PASSWORD "$(imagen postgres: ../authentik/compose.yaml)"
unset POSTGRES_PASSWORD
esperar_motor pg_isready -h 127.0.0.1 -U postgres
docker exec "$id" psql -U postgres -q -c 'CREATE ROLE lectura LOGIN'
docker exec -i "$id" psql -U lectura -d postgres -v ON_ERROR_STOP=1 -XqAt < propuestas/base.sql |
  comprobar postgresql sessions
cerrar_motor

arrancar_motor "$(imagen mongo: ../overleaf/compose.yaml)" --bind_ip 127.0.0.1 --wiredTigerCacheSizeGB 0.25
esperar_motor mongosh --quiet --eval 'db.runCommand({ping:1})'
docker exec "$id" mongosh --quiet --eval "$(cat propuestas/base.js)" | comprobar mongodb writable_primary
cerrar_motor

for motor in redis valkey; do
  if [[ "$motor" == redis ]]; then
    arrancar_motor "$(imagen redis: ../overleaf/compose.yaml)"
  else
    arrancar_motor "$(imagen valkey/valkey: ../immich/compose.yaml)"
  fi
  esperar_motor "$motor-cli" ping
  docker exec "$id" "$motor-cli" --raw INFO clients memory stats | comprobar "$motor" clients
  cerrar_motor
done

# Dos peticiones locales, una 2xx y otra 5xx. No se monta el Caddyfile del usuario.
docker run --network none --rm --entrypoint sh \
  caddy:2@sha256:4851e54a46b206517c574821bb5cc67f170d2156041e9fbc4c9193b45e84a75b -ec '
  printf "{\n metrics\n}\n:8080 {\n respond /salud 204\n respond 502\n}\n" > /tmp/Caddyfile
  caddy start --config /tmp/Caddyfile >/dev/null 2>&1
  wget -qO- http://127.0.0.1:8080/salud >/dev/null
  wget -qO- http://127.0.0.1:8080/ >/dev/null 2>&1 || true
  wget -qO- http://127.0.0.1:2019/metrics' | comprobar caddy http_5xx_total
for clase in 2 5; do
  grep -Eq "^homelab_app_http_${clase}xx_total.* 1(\.0)?$" "$tmp/app-caddy.prom"
done
arrancar_motor -e ND_PROMETHEUS_ENABLED=true "$(awk -F= '/^navidrome.image=/{print $2}' ../music/versions.lock)"
esperar_motor wget -qO- http://127.0.0.1:4533/ping
docker exec "$id" wget -qO- http://127.0.0.1:4533/metrics | comprobar navidrome library_media
cerrar_motor
grep -q '^homelab_app_library_album.* 0' "$tmp/app-navidrome.prom"

prom=$(imagen prom/prometheus: compose.yaml)
for fichero in "$tmp"/*.prom; do
  docker run --rm --network none -i --entrypoint=/bin/promtool "$prom" check metrics < "$fichero"
done
