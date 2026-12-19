#!/usr/bin/env bash
# Los binarios Linux se montan en lectura. Solo usa archivos de prueba en tmpfs.
set -euo pipefail
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
cd "$(dirname "$0")/.."
loki=$(realpath -e "${LOKI:?Ruta del binario Loki}")
python=python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
if [[ ${1:-} != --enlace ]]; then
  alloy=$(realpath -e "${ALLOY:?Ruta del binario Alloy}")
  docker run --network none --read-only --tmpfs /tmp:rw,noexec,size=256m --memory=768m --rm \
    -v "$PWD/tests:/lab/tests:ro" -v "$PWD/propuestas:/lab/propuestas:ro" \
    -v "$PWD/colectores:/lab/colectores:ro" -v "$loki:/usr/local/bin/loki:ro" -v "$alloy:/usr/local/bin/alloy:ro" \
    "$python" \
    sh -ec 'python3 -B /lab/propuestas/probar_logs.py && python3 -B /lab/tests/arranque_eventos.py && python3 -B /lab/tests/retencion_loki.py'
  exit 0
fi

# Prueba opcional de navegación. Loki comparte solo el loopback de Grafana.
tmp=$(mktemp -d)
cerrar_visor() {
  if [[ -n ${loki_id:-} ]]; then docker rm -fv "$loki_id" >/dev/null; fi
  if [[ -n ${grafana_id:-} ]]; then docker rm -fv "$grafana_id" >/dev/null; fi
  rm -r -- "$tmp"
}
trap cerrar_visor EXIT
sed 's|/var/lib/loki-homelab|/tmp/datos|g' propuestas/loki.yaml > "$tmp/loki.yaml"
cat > "$tmp/fuente.yaml" <<'YAML'
apiVersion: 1
datasources:
  - name: Loki
    type: loki
    uid: homelab-loki
    url: http://127.0.0.1:3100
    isDefault: true
    access: proxy
    editable: false
YAML
imagen=$(awk '/image: grafana\/grafana:/ {print $2}' compose.yaml)
export GF_SECURITY_ADMIN_PASSWORD="$(openssl rand -hex 24)"
grafana_id=$(docker run -d -p 127.0.0.1::3000 -e GF_SECURITY_ADMIN_PASSWORD \
  -e GF_ANALYTICS_REPORTING_ENABLED=false -e GF_ANALYTICS_CHECK_FOR_UPDATES=false \
  -e GF_PLUGINS_PREINSTALL_DISABLED=true -e GF_NEWS_NEWS_FEED_ENABLED=false \
  -v "$tmp/fuente.yaml:/etc/grafana/provisioning/datasources/fuente.yaml:ro" "$imagen")
loki_id=$(docker run -d --network "container:$grafana_id" --read-only --tmpfs /tmp:rw,noexec,size=256m --memory=768m \
  -v "$tmp/loki.yaml:/loki.yaml:ro" -v "$loki:/usr/local/bin/loki:ro" "$python" \
  loki -config.file=/loki.yaml -ingester.min-ready-duration=0s)
for _ in {1..60}; do
  if docker exec "$loki_id" python3 -c 'from urllib.request import urlopen; urlopen("http://127.0.0.1:3100/ready")' 2>/dev/null; then break; fi
  sleep 1
done
docker exec -i "$loki_id" python3 - <<'PY'
import json,time,urllib.request as req
body = {"streams": [{"stream": {"aplicacion": "caddy", "nivel": "error"},
                     "values": [[str(time.time_ns()), "http_5xx"]]}]}
r = req.Request("http://127.0.0.1:3100/loki/api/v1/push",
                data=json.dumps(body).encode(),headers={"Content-Type": "application/json"})
assert req.urlopen(r,timeout=5).status==204
PY
export URL="http://$(docker port "$grafana_id" 3000/tcp)"
for _ in {1..60}; do
  if curl -sf "$URL/api/health" >/dev/null; then break; fi
  sleep 1
done
node propuestas/prueba_enlace.cjs
