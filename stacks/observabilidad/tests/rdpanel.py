"""Validación de los paneles adaptados a textfile en la TSDB de laboratorio."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from colectores.vista_rdpanel import build
from colectores.rdpanel import parse, render, NAMES

raw='\n'.join(f'{key} 1' for key in NAMES)
assert parse(raw+'\nrdpanel_x{device="example"} 123')==dict.fromkeys(NAMES,1.)
assert 'device=' not in render(parse(raw+'\nrdpanel_x{device="example"} 123'),123)
assert 'rdpanel_hbbs_up' not in render({},123)
for bad in ('', raw.replace(' 1',' NaN'), raw+'\n'+raw):
    try:
        parse(bad)
    except ValueError:
        continue
    raise AssertionError('Se aceptó una muestra no válida')
base=os.environ['URL']
assert base.startswith('http://127.0.0.1:')
fin=int(os.environ['FIN'])
for panel in build()['panels']:
    for target in panel['targets']:
        for offset in (0,151):
            url=base+'/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?'
            with urlopen(url+urlencode(dict(time=fin+offset,query=target['expr'])),timeout=8) as resp:
                data=json.load(resp)['data']['result']
            if offset:
                assert not data, panel['id']
            elif os.getenv('ESCENARIO')=='caida':
                assert ([s['value'][1] for s in data]==['0'] if panel['id']==11 else not data),panel['id']
            else:
                assert len(data)==1, panel['id']
print('RD Panel · filtros, ausencia, lectura y caducidad verificadas')
