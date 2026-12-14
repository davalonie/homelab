#!/usr/bin/env bash
# Prueba HTTPS aislada. Solo datos y certificados efímeros de laboratorio.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
origen=$PWD
tmp=$(mktemp -d)
pid=
limpiar() {
    if [[ -n $pid ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" || true
    fi
    rm -rf -- "$tmp"
}
trap limpiar EXIT
python3 -B - "$tmp" <<'PY'
from pathlib import Path
import sys
from unittest.mock import patch
from test_colectores import mod, FILA, CONFIG, stats

base = Path(sys.argv[1])
with patch.object(mod, "inventario", return_value=[FILA]), patch.object(mod, "estadisticas", return_value=stats(8)):
    assert mod.ejecutar("docker", CONFIG, base / "estado.json", base / "motor.prom") == 0
PY
cd "$tmp"
sed "s|/etc/homelab-metricas|$tmp|g" "$origen/web.yaml" > web.yaml
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
    -subj '/CN=Prueba' -keyout ca.key -out ca-prometheus.crt 2>/dev/null
for nombre in servidor cliente; do
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
        -subj "/CN=$nombre" -keyout "$nombre.key" -out "$nombre.csr" 2>/dev/null
    if [[ $nombre == servidor ]]; then
        printf 'subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n' > extensiones
    else
        printf 'extendedKeyUsage=clientAuth\n' > extensiones
    fi
    openssl x509 -req -in "$nombre.csr" -CA ca-prometheus.crt -CAkey ca.key -CAcreateserial \
        -out "$nombre.crt" -days 1 -extfile extensiones 2>/dev/null
done
puerto=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
prometheus-node-exporter --collector.disable-defaults --collector.textfile \
    --collector.textfile.directory="$tmp" --web.disable-exporter-metrics \
    --web.listen-address="127.0.0.1:$puerto" --web.config.file=web.yaml > log 2>&1 &
pid=$!
url="https://127.0.0.1:$puerto/metrics"
curl --noproxy '*' -fs --max-time 3 --retry 4 --retry-connrefused --cacert ca-prometheus.crt \
    --cert cliente.crt --key cliente.key "$url" > recibido
if curl --noproxy '*' -fs --max-time 3 --cacert ca-prometheus.crt "$url" >/dev/null; then
    echo "Se permitió acceso sin certificado" >&2
    exit 1
fi
grep -q '^node_textfile_scrape_error 0$' recibido
grep -q '^homelab_docker_success{motor="vm"} 1$' recibido
grep -q '^homelab_docker_memory_bytes{.*servicio="video".*} 8192$' recibido
if grep -Eq 'privado|interno|node_cpu_seconds_total' recibido; then exit 1; fi
echo "Textfile y acceso mutuo TLS correctos"
