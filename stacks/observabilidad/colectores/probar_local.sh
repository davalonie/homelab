#!/usr/bin/env bash
# Prueba el canal Unix con activación por descriptor heredado, sin exponer puertos.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
export NODE_EXPORTER=${NODE_EXPORTER:-$(command -v prometheus-node-exporter)}
test -x "$NODE_EXPORTER"
prom=$(awk '/image: prom\/prometheus:/ {print $2}' ../compose.yaml)
tmp=$(mktemp -d)
limpiar() {
  if [[ -n ${pid:-} ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" || true; fi
  rm -rf -- "$tmp"
}
trap limpiar EXIT
mkdir "$tmp"/{socket,textfile}
chmod 0711 "$tmp/socket"
for motor in demo identidad remoto; do
  cat > "$tmp/textfile/$motor.prom" <<EOF
# HELP homelab_docker_success success (docker).
# TYPE homelab_docker_success gauge
homelab_docker_success{motor="$motor"} 1
# HELP homelab_docker_restarts_total restarts total (docker).
# TYPE homelab_docker_restarts_total counter
homelab_docker_restarts_total{motor="$motor",proyecto="demo",servicio="web"} 2
EOF
done
echo 'ignorar 42' >> "$tmp/textfile/demo.prom"
python3 -IB - "$tmp" <<'PY' > "$tmp/registro" 2>&1 &
import os, socket, sys
s = socket.socket(socket.AF_UNIX)
s.bind(sys.argv[1] + '/socket/metrics.sock')
s.listen(5)
os.chmod(s.getsockname(), 0o660)
os.dup2(s.fileno(), 3)
os.set_inheritable(3, True)
os.environ.update(LISTEN_PID=str(os.getpid()), LISTEN_FDS='1')
exe = os.environ['NODE_EXPORTER']
os.execl(exe, exe, '--web.systemd-socket', '--collector.disable-defaults',
         '--collector.textfile', '--collector.textfile.directory='+sys.argv[1]+'/textfile',
         '--web.disable-exporter-metrics')
PY
pid=$!
for i in {1..50}; do
  [[ -S $tmp/socket/metrics.sock ]] && break
  sleep .1
done
curl -sm 5 -f --unix-socket "$tmp/socket/metrics.sock" http://localhost/metrics > "$tmp/metrics" || { cat "$tmp/registro"; exit 1; }
grep -q '^node_textfile_scrape_error 0$' "$tmp/metrics"
grep -q '^ignorar ' "$tmp/metrics"
! grep -q '^node_cpu_' "$tmp/metrics" || exit 1
{ echo 'scrape_configs:'; sed 's/^/  /;s/scrape_interval: 60s/scrape_interval: 6s/' docker-local.yaml; } > "$tmp/prom.yml"
chmod 0644 "$tmp/prom.yml"
docker run --network none --rm --user "65534:$(id -g)" -v "$tmp/socket:/run/docker-metrics:ro" \
  -v "$tmp/prom.yml:/prom.yml:ro" --entrypoint /bin/sh "$prom" -ec '
  promtool check config /prom.yml
  prometheus --config.file=/prom.yml --storage.tsdb.path=/tmp/lab >/tmp/log 2>&1 &
  pid=$!
  trap "kill $pid || true" EXIT
  for i in $(seq 1 16); do
    if promtool query instant http://127.0.0.1:9090 "homelab_docker_success{job=\"docker-local\"} == 1" 2>/dev/null |grep -q demo; then
      promtool query instant http://127.0.0.1:9090 "scrape_samples_post_metric_relabeling == 7" |grep docker-local
      promtool query instant http://127.0.0.1:9090 "sum(homelab_docker_restarts_total) == 6" |grep -F "{} => 6"
      exit 0
    fi
    sleep 1
  done
  wget -qO- http://127.0.0.1:9090/api/v1/targets
  exit 1'
