"""Aserciones de estado en el laboratorio de muestras deterministas."""
import json
import os
from urllib.parse import urlencode
from urllib.request import urlopen
from consultas import consultas, resolver

URL=os.environ['URL']
assert URL.startswith('http://127.0.0.1:')
fin=int(os.environ['FIN'])
escenario=os.environ.get('ESCENARIO','normal')
queries={k:q for k,q,_,_ in consultas(True)}


def evaluar(q, instante=fin, periodo=3600):
    expr=resolver(queries.get(q+'/A',q),periodo,'vm.example.org:8085')
    url=URL+'/api/datasources/proxy/uid/homelab-prometheus/api/v1/query?'
    with urlopen(url+urlencode(dict(query=expr,time=instante)),timeout=10) as r:
        return [float(s['value'][1]) for s in json.load(r)['data']['result']]


if escenario=='normal':
    assert evaluar('resumen/1')==[1]
    assert evaluar('resumen/2')==[5]
    assert evaluar('resumen/3')==[1]
    assert evaluar('resumen/4')==[6]
    assert evaluar('discos/13')[0]>0
    assert evaluar('energia/21')==[0]
    assert evaluar('kuma/3',fin-140*60)==[1]
    assert evaluar('copias/3')==[0]
elif escenario=='carga':
    for k in ['resumen/5','resumen/6','resumen/7','discos/2']:
        assert evaluar(k)[0]>=95,k
    assert evaluar('energia/21')==[2]
    assert evaluar('energia/27')[0]>=1
    assert evaluar('sql/6')==[1]
elif escenario=='caida':
    assert evaluar('resumen/1')==[0]
    assert evaluar('resumen/2')==[4]
    assert evaluar('resumen/4')==[]
    assert evaluar('kuma/3')==[1]
    assert evaluar('rustdesk/1')==[0]
    assert evaluar('rustdesk/5')==[]
    assert evaluar('copias/3')==[1]
elif escenario=='reinicio':
    assert evaluar('count(count_over_time(container_memory_working_set_bytes{name="immich-server-1"}[1h]))')==[2]
    assert len(evaluar('debian/6'))==6
    assert min(evaluar('debian/6'))>0
elif escenario=='hueco':
    assert evaluar('resumen/1',fin-1200)==[]
    assert evaluar('energia/3')==[]
    assert evaluar('energia/14')[0]<95
elif escenario=='sin-dram':
    for k in ['energia/1','energia/3','energia/11','energia/14']:
        assert evaluar(k)==[]
elif escenario=='corto':
    assert evaluar('energia/7')==[]
    assert evaluar('energia/3',periodo=86400)==[]
    assert evaluar('discos/13')==[]
else:
    raise ValueError(escenario)
print(escenario,'OK')
