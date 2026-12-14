#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
imagen=$(awk '/image: prom\/prometheus:/ {print $2}' compose.yaml)
promtool_local() {
  docker run --rm --network none -i --entrypoint=/bin/promtool \
    -v "$PWD/propuestas:/tests:ro" "$imagen" "$@"
}
for job in kuma rdpanel mssql; do
  promtool_local check config --syntax-only "/tests/$job.yaml"
done
promtool_local check rules /tests/alertas.yaml
promtool_local test rules /tests/alertas.test.yaml
docker compose --env-file .env.example -f compose.cadvisor.yaml config --quiet
docker compose --env-file .env.example --profile pve -f compose.yaml config --format json |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["configs"]["prometheus"]["content"])' |
  promtool_local check config --syntax-only /dev/stdin
python3 -B -m unittest discover -s propuestas
