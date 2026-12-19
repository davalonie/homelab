#!/usr/bin/env bash
# Ejecutar únicamente en Docker local. Crea una red y una TSDB desechables.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${CENTRO_DOCKER:-0} == 1 ]]; then export FASE_DOCKER=1; fi
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
tmp=$(mktemp -d)
nombre="lab-${tmp##*.}"
prom=$(awk '/image: prom\/prometheus:/ {print $2}' compose.yaml)
graf=$(awk '/image: grafana\/grafana:/ {print $2}' compose.yaml)
fin=${FIN:-1797184800}
limpiar() {
  for id in "${g:-}" "${p:-}"; do
    if [[ -n $id ]]; then docker rm -fv "$id" >/dev/null; fi
  done
  if [[ -n ${red:-} ]]; then docker network rm "$red" >/dev/null; fi
  rm -rf -- "$tmp"
}
trap limpiar EXIT
mkdir "$tmp"/{tsdb,dash}
cp grafana/dashboards/*.json "$tmp/dash/"
if [[ ${OPCIONALES:-0} == 1 ]]; then cp opcionales/*.json "$tmp/dash/"; fi
if [[ ${LECTORES:-0} == 1 || ${FASE_DOCKER:-0} == 1 ]]; then cp opcionales/{motores,nvme}.json "$tmp/dash/"; fi
if [[ ${KUMA:-0} == 1 ]]; then python3 -B propuestas/activar_kuma.py --salida "$tmp/dash"; fi
if [[ ${HISTORICO:-0} == 1 ]]; then python3 -B tests/vista.py > "$tmp/dash/historico.json"; fi
if [[ ${RDPANEL:-0} == 1 ]]; then
  opciones_rd=()
  if [[ -n ${RD_CORTE:-} ]]; then opciones_rd+=(--corte "$RD_CORTE"); fi
  python3 -B colectores/vista_rdpanel.py "${opciones_rd[@]}" > "$tmp/dash/rustdesk.json"
fi
if [[ ${FASE_DOCKER:-0} == 1 ]]; then python3 -B propuestas/fase_docker.py "$tmp/dash" aplicaciones identidad metricas remoto datos --contraste tests/imagenes.example.csv --invitados tests/invitados.example.json; fi
if [[ ${CENTRO_DOCKER:-0} == 1 ]]; then python3 -B propuestas/centro_docker.py "$tmp/dash" tests/proyectos.example.json; fi
if [[ ${SQL_LOCAL:-0} == 1 ]]; then python3 -B colectores/vista_sql.py > "$tmp/dash/sql.json"; fi
if [[ ${DNS_LOCAL:-0} == 1 ]]; then python3 -B colectores/vista_dns.py "$tmp/dash"; fi
if [[ ${ANTES:-0} == 1 ]]; then
  for f in debian hosts energia; do
    git show "11138916cc05837058124a93817ec21bd6bce5bc:stacks/observabilidad/grafana/dashboards/$f.json" > "$tmp/dash/antes-$f.json"
    sed -i 's/"uid": "homelab-/"uid": "antes-/;s/"uid": "antes-prometheus"/"uid": "homelab-prometheus"/;s/"title": "Homelab · /"title": "Antes · /;s/"homelab"/"antes"/g' "$tmp/dash/antes-$f.json"
  done
fi
printf 'global:\n  scrape_interval: 15s\nscrape_configs: []\n' > "$tmp/prom.yml"
python3 tests/muestras.py --fin "$fin" --escenario "${ESCENARIO:-normal}" > "$tmp/datos.om"
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$tmp:/lab" --entrypoint /bin/promtool "$prom" tsdb create-blocks-from openmetrics --max-block-duration=8d /lab/datos.om /lab/tsdb >/dev/null
# Grafana usa otro UID. Abrir solo las plantillas en la carpeta temporal privada,
# también cuando la sesión utiliza umask 077 para las muestras y las capturas.
chmod 755 "$tmp/dash"
chmod 644 "$tmp/dash/"*.json
red=$(docker network create "$nombre")
p=$(docker run -d --network "$nombre" --network-alias prometheus --user "$(id -u):$(id -g)" -v "$tmp/tsdb:/prometheus" -v "$tmp/prom.yml:/prom.yml:ro" "$prom" --config.file=/prom.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=15d)
g=$(docker run -d --network "$nombre" -p 127.0.0.1::3000 \
  -e GF_AUTH_ANONYMOUS_ENABLED=true -e GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer \
  -e GF_SECURITY_ADMIN_PASSWORD="$(openssl rand -hex 24)" -e GF_USERS_DEFAULT_LANGUAGE=es-ES \
  -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_ANALYTICS_CHECK_FOR_UPDATES=false \
  -e GF_PLUGINS_PREINSTALL_DISABLED=true -e GF_NEWS_NEWS_FEED_ENABLED=false \
  -v "$PWD/grafana/datasource.yaml:/etc/grafana/provisioning/datasources/prometheus.yaml:ro" \
  -v "$PWD/grafana/provider.yaml:/etc/grafana/provisioning/dashboards/homelab.yaml:ro" \
  -v "$tmp/dash:/etc/grafana/homelab-dashboards:ro" "$graf")
export URL="http://$(docker port "$g" 3000/tcp)" FIN="$fin"
for n in {1..90}; do
  if curl -sf "$URL/api/dashboards/uid/homelab-energia" >/dev/null; then break; fi
  [[ $(docker inspect --format '{{.State.Running}}' "$g") == true ]] || { echo "Grafana se detuvo durante la carga" >&2; exit 1; }
  sleep 1
done
curl -fsS "$URL/api/health"
echo "Grafana en $URL · muestras hasta $FIN · $tmp/dash"
if (( $# )); then "$@"; else read -rp 'Intro para eliminar el laboratorio. '; fi
