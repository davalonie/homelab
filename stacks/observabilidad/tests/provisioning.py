"""Contrasta lo que Grafana realmente ha aprovisionado en el laboratorio."""
import json
import os
import sys
from pathlib import Path
from urllib.request import urlopen

url = os.environ['URL']
assert url.startswith('http://127.0.0.1:')


def get(path):
    with urlopen(url+'/api/'+path, timeout=10) as r:
        return json.load(r)


def estructura(dashboard):
    return [(p['id'],p['title'],[t.get('expr') for t in p.get('targets',[])])
            for p in dashboard['panels']]


base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
esperados = {}
for carpeta in ['grafana/dashboards']+(['opcionales'] if os.getenv('OPCIONALES')=='1' else []):
    for ruta in (base/carpeta).glob('*.json'):
        d = json.loads(ruta.read_text())
        esperados[d['uid']] = d
if os.getenv('LECTORES') == '1':
    for nombre in ('motores','nvme'):
        d = json.loads((base/'opcionales'/(nombre+'.json')).read_text())
        esperados[d['uid']] = d
if os.getenv('RDPANEL') == '1':
    from colectores.vista_rdpanel import build
    panel = build(int(os.environ["RD_CORTE"]) if os.getenv("RD_CORTE") else None)
    esperados[panel['uid']] = panel
if os.getenv('KUMA') == '1':
    from propuestas.activar_kuma import compilar
    kuma = json.loads((base/'opcionales/kuma.json').read_text())
    esperados[kuma['uid']] = kuma
    esperados['homelab-resumen'] = compilar(esperados['homelab-resumen'], kuma)
if os.getenv('HISTORICO') == '1':
    from vista import check
    archivo = check()
    esperados[archivo['uid']] = archivo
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
    assert estructura(d) == estructura(real['dashboard']), uid
print(len(esperados),'dashboards provisionados con sus paneles y fuente Prometheus')
