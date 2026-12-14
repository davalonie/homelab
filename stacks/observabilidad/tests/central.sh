#!/usr/bin/env bash
# Un namespace sin salida. Los tres procesos comparten exclusivamente loopback.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
export ALLOY LOKI LAB_UID LAB_GID LAB_CERTS HUELLA_PROXY HUELLA_MOTOR
ALLOY=$(realpath -e "${ALLOY:?}")
LOKI=$(realpath -e "${LOKI:?}")
LAB_UID=$(id -u)
LAB_GID=$(id -g)
umask 077
LAB_CERTS=$(mktemp -d)
proyecto="prueba-central-$(openssl rand -hex 8)"
lab() { docker compose -p "$proyecto" -f propuestas/central/laboratorio.yaml "$@"; }
limpiar() {
  if [[ ${arranque:-0} == 1 ]]; then
    if [[ $1 != 0 ]]; then lab logs --tail 8 >&2 || true; fi
    lab down --timeout 5 --volumes
  fi
  rm -rf -- "$LAB_CERTS"
}
trap 'limpiar $?' EXIT
(
  cd "$LAB_CERTS"
  mkdir servidor clientes
  openssl req -new -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days 1 -subj /CN=Prueba -keyout ca.key -out ca.crt 2>/dev/null
  for nombre in servidor proxy motor ajeno; do
    destino=clientes
    ext=extendedKeyUsage=clientAuth
    if [[ $nombre == servidor ]]; then
      destino=servidor
      ext=$'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:receptor.example.org'
    fi
    openssl req -new -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
      -subj "/CN=$nombre" -keyout "$destino/$nombre.key" -out peticion 2>/dev/null
    openssl x509 -req -in peticion -CA ca.crt -CAkey ca.key -CAcreateserial -days 1 \
      -extfile <(echo "$ext") -out "$destino/$nombre.crt" 2>/dev/null
    cp ca.crt "$destino/"
  done
)
huella_certificado() {
  openssl x509 -in "$LAB_CERTS/clientes/$1.crt" -outform DER | sha256sum | cut -d' ' -f1
}
HUELLA_PROXY=$(huella_certificado proxy)
HUELLA_MOTOR=$(huella_certificado motor)
lab config --quiet
arranque=1
lab up -d
id=$(lab ps -q loki)
[[ $(docker inspect --format '{{.HostConfig.NetworkMode}}' "$id") == none ]]
python=$(docker inspect --format '{{.Config.Image}}' "$id")
docker run --rm --network "container:$id" --read-only --cap-drop ALL \
  --user "$LAB_UID:$LAB_GID" -v "$LAB_CERTS/clientes:/tls:ro" \
  -v "$PWD/tests/central.py:/central.py:ro" "$python" python3 -IB /central.py
for nombre in alloy loki entrada; do
  cid=$(lab ps -q "$nombre")
  docker exec "$cid" sh -ec 'grep -E "^(Pss|Private_Dirty|Private_Clean):" /proc/1/smaps_rollup' | awk -v nombre="$nombre" '{print nombre,$1,$2/1024,"MiB"}'
  docker inspect --format '{{.State.OOMKilled}} {{.RestartCount}} {{.HostConfig.Memory}} {{.HostConfig.MemorySwap}}' "$cid" |
    awk -v nombre="$nombre" '$1!="false" || $2 || !$3 || $3!=$4 {exit 1} {print nombre,"límite MiB",$3/1048576}'
  docker exec "$cid" sh -ec 'cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.swap.max /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak; grep -E "^(anon|inactive_file) " /sys/fs/cgroup/memory.stat; grep "^VmRSS" /proc/1/status' |
    awk 'NR==1 {if($1=="max") exit 1; print "Máximo efectivo MiB",$1/1048576} NR==2 && $1!=0 {exit 1} NR==3 {m=$1} NR==4 {print "Pico cgroup MiB",$1/1048576} $1=="inactive_file" {print "Activa aprox. MiB",(m-$2)/1048576} $1=="anon" {print "Anónima MiB",$2/1048576} $1=="VmRSS:" {print "RSS MiB",$2/1024}'
done
