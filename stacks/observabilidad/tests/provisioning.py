"""Contrasta lo que Grafana realmente ha aprovisionado en el laboratorio."""
import json
import os
from pathlib import Path
from urllib.request import urlopen

url = os.environ['URL']
assert url.startswith('http://127.0.0.1:')


def get(path):
    with urlopen(url+'/api/'+path, timeout=10) as r:
        return json.load(r)


base = Path(__file__).resolve().parents[1]
esperados = {}
for carpeta in ['grafana/dashboards']+(['opcionales'] if os.getenv('OPCIONALES')=='1' else []):
    for ruta in (base/carpeta).glob('*.json'):
        d = json.loads(ruta.read_text())
        esperados[d['uid']] = d
cargados = {r['uid'] for r in get('search?type=dash-db')}
if os.getenv('ANTES')=='1':
    cargados -= {'antes-energia','antes-hosts','antes-debian'}
assert cargados == set(esperados), cargados.symmetric_difference(esperados)
assert get('health')['version']=='13.3.2'
assert get('datasources/uid/homelab-prometheus')['type']=='prometheus'
for uid, d in esperados.items():
    real = get('dashboards/uid/'+uid)
    assert real['meta']['provisioned']
    assert d['title']==real['dashboard']['title']
    assert {p['id'] for p in d['panels']}=={p['id'] for p in real['dashboard']['panels']}
print(len(esperados),'dashboards provisionados con sus paneles y fuente Prometheus')
