#!/usr/bin/env bash
# Laboratorio Linux sin red. RSS cuenta páginas compartidas varias veces. PSS las reparte.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
bin=$(realpath -e "${ALLOY:?Ruta del binario de Alloy}")
work=$(mktemp -d)
ids=()
limpiar() {
  for id in "${ids[@]}"; do docker rm -fv "$id" >/dev/null; done
  rm -rf -- "$work"
}
trap limpiar EXIT
iniciar() {
  local id
  id=$(docker run -d --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" --tmpfs /tmp:size=32m,mode=1777 --memory=384m --memory-swap=384m \
    -e GOMAXPROCS=2 -v "$1:/bin/alloy:ro" -v "$PWD/propuestas/central/central.alloy:/central.alloy:ro" \
    python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b \
    /bin/alloy run --disable-reporting --storage.path=/tmp/alloy --server.http.listen-addr=127.0.0.1:12345 /central.alloy)
  ids+=("$id")
  sleep 4
}
medir() {
  for id in "${ids[@]}"; do
    docker exec "$id" cat /proc/1/smaps_rollup
  done | awk -v caso="$1" '$1=="Rss:" {rss+=$2} $1=="Pss:" {pss+=$2} END {if(!pss) exit 1; printf "%s · RSS total %.1f MiB · PSS total %.1f MiB\n",caso,rss/1024,pss/1024}'
}
iniciar "$bin"
medir 'Una instancia sin tráfico'
iniciar "$bin"
medir 'Dos instancias, mismo archivo'
docker rm -fv "${ids[1]}" >/dev/null
unset 'ids[1]'
cp --reflink=never "$bin" "$work/copia"
iniciar "$work/copia"
medir 'Dos instancias, archivos independientes'
