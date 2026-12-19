#!/usr/bin/env bash
# Todos los procesos de prueba comparten un loopback sin salida ni puertos publicados.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
umask 077
lab=$(mktemp -d)
ids=()
limpiar() {
  for id in "${ids[@]}"; do
    if [[ $1 != 0 ]]; then docker logs --tail 8 "$id" >&2 || true; fi
    docker rm -f -v "$id" >/dev/null || true
  done
  rm -rf -- "$lab"
}
trap 'limpiar $?' EXIT
(
  cd "$lab"
  mkdir servidor clientes
  openssl req -new -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days 1 -subj /CN=Prueba -keyout ca.key -out ca.crt 2>/dev/null
  for nombre in servidor identidad remoto datos ajeno; do
    destino=clientes
    ext=extendedKeyUsage=clientAuth
    if [[ $nombre == servidor ]]; then
      destino=servidor
      ext=$'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1'
    fi
    openssl req -new -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
      -subj "/CN=$nombre" -keyout "$destino/$nombre.key" -out peticion 2>/dev/null
    openssl x509 -req -in peticion -CA ca.crt -CAkey ca.key -CAcreateserial -days 1 \
      -extfile <(echo "$ext") -out "$destino/$nombre.crt" 2>/dev/null
    cp ca.crt "$destino/"
  done
)
mkdir "$lab/salida"
python3 -IB - "$lab" <<'PY'
from pathlib import Path
import hashlib, json, ssl, sys
d=Path(sys.argv[1])
def huella(nombre):
    cert=(d/"clientes"/(nombre+".crt")).read_text()
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert)).hexdigest()
(d/"huellas.json").write_text(json.dumps({huella(k): k for k in ("identidad","remoto","datos")}))
PY

base=propuestas/central/laboratorio.yaml
python=$(awk '/image: python:/{print $2; exit}' "$base")
caddy=$(awk '/image: caddy:/{print $2; exit}' "$base")
node=prom/node-exporter:v1.9.1@sha256:d00a542e409ee618a4edc67da14dd48c5da66726bbd5537ab2af9c1dfc442c8a
comun=(--read-only --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)"
       --tmpfs /tmp:mode=1777,size=8m -e GOMAXPROCS=2 --memory=96m --memory-swap=96m)
codigo=(-v "$PWD/opcionales/rustdesk.json:/lab/opcionales/rustdesk.json:ro" -v "$PWD/colectores:/lab/colectores:ro" -v "$PWD/tests/envio:/lab/prueba:ro")
ensayo=("$python" python3 -I -X pycache_prefix=/tmp/cache /lab/prueba/prueba.py)
receptor=$(docker run -d "${comun[@]}" --network none "${codigo[@]}" \
  -v "$lab/huellas.json:/huellas.json:ro" -v "$lab/salida:/salida" "${ensayo[@]}" servidor)
ids+=("$receptor")
red=(--network "container:$receptor")
entrada=$(docker run -d "${comun[@]}" "${red[@]}" --tmpfs /config:mode=1777,size=4m \
  --tmpfs /data:mode=1777,size=4m -v "$lab/servidor:/tls:ro" \
  -v "$PWD/tests/envio/Caddyfile:/etc/caddy/Caddyfile:ro" "$caddy" \
  caddy run --config /etc/caddy/Caddyfile --adapter caddyfile)
ids+=("$entrada")
agente=$(docker run -d "${comun[@]}" "${red[@]}" -v "$lab/salida:/salida:ro" "$node" \
  --web.listen-address=127.0.0.1:9100 --collector.disable-defaults --collector.textfile \
  --collector.textfile.directory=/salida)
ids+=("$agente")
cliente() {
  docker run --rm -e SIN_CACHE="${SIN_CACHE:-0}" "${comun[@]}" "${red[@]}" "${codigo[@]}" \
    -v "$lab/clientes:/tls:ro" "${ensayo[@]}" "$1"
}
cpu() {
  docker exec "$1" cat /proc/1/stat | awk '{print $14+$15}'
}
mide() {
  local a b fin_a fin_b
  a=$(cpu "$entrada")
  b=$(cpu "$receptor")
  if [[ $1 == reposo ]]; then sleep 60; else cliente corrida; fi
  fin_a=$(cpu "$entrada")
  fin_b=$(cpu "$receptor")
  awk -v hz="$(getconf CLK_TCK)" -v a="$((fin_a-a))" -v b="$((fin_b-b))" -v n="$2" \
    'BEGIN{print "CPU ms por ronda, Caddy", 1000*a/hz/n, "receptor", 1000*b/hz/n}'
}
sleep 1
cliente comprobar
mide carga 21
cliente verificar
for id in "$entrada" "$receptor"; do
  docker exec "$id" cat /proc/1/smaps_rollup | awk '/^Pss:/ {print "PSS MiB", $2/1024}'
done
if [[ ${REPOSO:-1} == 1 ]]; then
  echo "Reposo durante un minuto"
  mide reposo 1
fi

# No incluir el trabajo de este Prometheus acelerado en las mediciones de CPU.
prom=$(awk '/image: prom\/prometheus:/ {print $2}' compose.yaml)
tsdb=$(docker run -d --read-only --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" "${red[@]}" --memory=256m --memory-swap=256m \
  --tmpfs /prometheus:mode=1777,size=64m -v "$PWD/tests/envio/prometheus.yaml:/lab.yaml:ro" \
  "$prom" --config.file=/lab.yaml --storage.tsdb.path=/prometheus --web.listen-address=127.0.0.1:9090)
ids+=("$tsdb")
cliente consultas
