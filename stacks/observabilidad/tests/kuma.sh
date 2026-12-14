#!/usr/bin/env bash
# Prometheus real, sin puertos publicados, dos URL con el mismo identificador.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
tmp=$(mktemp -d)
retirar() {
  for id in "${p:-}" "${k:-}"; do
    if [[ -n $id ]]; then docker rm -fv "$id" >/dev/null; fi
  done
  if [[ -n ${red:-} ]]; then docker network rm "$red" >/dev/null; fi
  rm -rf -- "$tmp"
}
trap retirar EXIT
python3 -B - "$tmp" <<'PY'
from propuestas.fuente_kuma import *
import sys
root=Path(sys.argv[1])
db=sqlite3.connect(':memory:')
db.execute("create table monitor(id text, url text, hostname text, port integer, active integer, type text)")
db.execute("insert into monitor values('1','https://example.org/new',NULL,NULL,1,'http')")
rows=[dict(monitor_id='1',monitor_url='https://example.org/'+s,monitor_hostname='',monitor_port='',monitor_type='http') for s in ('old','new')]
aliases={'1':'Prueba'}
actual=monitores(db,rows,aliases)
assert list(actual.values())==rows[1:]
config=json.loads(trabajo(actual,aliases))
job=config['scrape_configs'][0]
assert job['scrape_interval']=='60s'
job.update(scrape_interval='1s',scrape_timeout='900ms')
(root/'job').write_text(json.dumps(config))
(root/'config').write_text('scrape_config_files: [/run/secrets/kuma_scrape]\n')
(root/'key').write_text('prueba')
(root/'metrics').write_text(''.join(
    'monitor_status{'+','.join(f'{k}="{v}"' for k,v in row.items())+'} '+str(i)+'\n'
    for i,row in enumerate(rows))+'monitor_uptime_ratio 1\n')
for file in root.iterdir():
    file.chmod(0o644)
PY
cat > "$tmp/server.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
from base64 import b64encode
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/metrics' or self.headers.get('Authorization')!='Basic '+b64encode(b':prueba').decode():
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header('Content-Type','text/plain; version=0.0.4')
        self.end_headers()
        self.wfile.write(open('/metrics','rb').read())
HTTPServer(('',3001),Handler).serve_forever()
PY
red=$(docker network create --internal "kuma-${tmp##*.}")
k=$(docker run --rm -d --network "$red" --network-alias uptime-kuma -v "$tmp/metrics:/metrics:ro" -v "$tmp/server.py:/server.py:ro" python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 python -B /server.py)
p=$(docker run --rm -d --network "$red" --network-alias prometheus -v "$tmp/job:/run/secrets/kuma_scrape:ro" -v "$tmp/key:/run/secrets/kuma_metrics:ro" -v "$tmp/config:/conf:ro" "$(awk '/image: prom\/prometheus:/ {print $2}' compose.yaml)" --config.file=/conf --storage.tsdb.path=/prometheus)
docker exec -i -e PROM_HOST=prometheus "$k" python -B - <<'PY'
import urllib.request as u,time,json
for _ in range(25):
    try:
        data=json.load(u.urlopen('http://'+__import__('os').environ['PROM_HOST']+':9090/api/v1/query?query=monitor_status',timeout=2))['data']['result']
        if data:break
    except OSError:pass
    time.sleep(1)
else:raise TimeoutError('No se ha recogido Kuma')
assert len(data)==1 and data[0]['value'][1]=='1'
assert data[0]['metric']=={'__name__':'monitor_status','job':'kuma','instance':'uptime-kuma:3001','servicio':'Prueba'}
print('Kuma · la URL anterior queda fuera y solo se conserva el alias')
PY
