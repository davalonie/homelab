"""Verifica estructura/matriz del catálogo, sin consultar Grafana."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

BASE = Path(__file__).resolve().parents[1]
REV = '11138916cc05837058124a93817ec21bd6bce5bc'
CARPETA = 'grafana/dashboards'
NOMBRES = ['debian','energia','hosts']
SHA = ['abe2fd9e3a77695e1904417e5bb4366f9085b3016969db439d568503dc4cd5d1',
       '0c205ec8585379e57df3cd7236c3111a335a2c2df9e1197e80bc33124e6e253c',
       '086d1e2707941d23ccddf40283d991b6b94478371478a9585d78504696a067c1']
FUENTE = {'uid':'homelab-prometheus','type':'prometheus'}


def catalogo():
    texto = ['# Inventario y matriz de conservación','',
             'Referencia Git `'+REV+'`. Los números son los ID de panel de cada UID. '
             'Consulta las expresiones de partida en los desplegables. Los enlaces a los JSON muestran las expresiones nuevas.',
             '', 'Esta matriz describe las plantillas base. El [generador de la fase Docker](fase-docker.md) '
             'conserva las consultas del sistema operativo en 03b y traslada las de cAdvisor a 04. '
             'El UID de Debian se mantiene. El detalle 04c admite también las réplicas de los LXC.',
             '', 'Los originales usaban `homelab-prometheus`, etiqueta `homelab`, enlaces con rango a todos los dashboards de esa etiqueta y un enlace externo a `/disponibilidad`. '
             'Se mantiene la fuente y el acceso a Kuma. El menú **Explorar** agrupa la etiqueta y **Resumen** vuelve al inicio. '
             'Se conserva el intervalo inicial de 6 h. El refresco de página pasa de 30 s a 1 min. La frecuencia de adquisición sigue intacta.',
             '']
    nuevos={}
    numeros={}
    for carpeta in (CARPETA,'opcionales'):
        for ruta in sorted((BASE/carpeta).glob('*.json')):
            d=json.loads(ruta.read_text())
            assert d['uid']=='homelab-'+ruta.stem and d['uid'] not in nuevos
            numero, separador, titulo = d['title'].partition(' · ')
            assert separador and titulo and re.fullmatch(r'[0-9]{2}[a-z]?',numero), ruta
            assert numero not in numeros, f'Número {numero} repetido en {numeros[numero]} y {ruta}'
            numeros[numero]=ruta
            nuevos[d['uid']]=d
            assert d['schemaVersion']==39
            ids, ocupadas=set(),set()
            for p in d['panels']:
                assert p['id'] not in ids
                ids.add(p['id'])
                g=p['gridPos']
                assert min(g.values())>=0 and g['x']+g['w']<=24 and g['w'] and g['h']
                for x in range(g['x'],g['x']+g['w']):
                    for y in range(g['y'],g['y']+g['h']):
                        assert (x,y) not in ocupadas
                        ocupadas.add((x,y))
                if p['type']=='row':
                    continue
                assert p['description'] and p['datasource']==FUENTE
                assert p['targets'] and all(t['instant']!=t['range'] for t in p['targets'])
                assert not any('or vector(0)' in t['expr'] for t in p['targets'])
            if carpeta==CARPETA:
                assert not re.search(r'homelab_(mssql|backup)|rdpanel_|monitor_status',ruta.read_text())
    for d in nuevos.values():
        for uid in re.findall('/d/([a-z0-9-]+)/',json.dumps(d)):
            assert uid in nuevos
        assert any(l.get('url')=='/disponibilidad' for l in d['links'])
    for nombre, sha in zip(NOMBRES,SHA):
        raw=subprocess.check_output(['git','show',REV+':stacks/observabilidad/'+CARPETA+'/'+nombre+'.json'],cwd=BASE)
        assert hashlib.sha256(raw).hexdigest()==sha
        old=json.loads(raw)
        new=nuevos[old['uid']]
        actuales={p['id']:p for p in new['panels']}
        variables={v['name'] for v in new['templating']['list']}
        assert all(v['name'] in variables for v in old['templating']['list'])
        texto += ['## '+old['title'],'','UID `'+old['uid']+'` · SHA-256 `'+sha+'`','',
                  '| ID conservado | Antes | Ahora |','| --- | --- | --- |']
        for p in old['panels']:
            actual=actuales[p['id']]
            assert len(actual.get('targets',[]))==len(p.get('targets',[]))
            texto.append(f"| {p['id']} | {p['title'] or 'Cabecera con margen'} | {actual['title']} |")
        texto+=['','<details><summary>Variables y expresiones originales</summary>','','```text']
        for v in old['templating']['list']:
            texto.append(f"{v['name']} = {v['query']}")
        for p in old['panels']:
            for t in p.get('targets',[]):
                texto.append(f"\n{p['id']}{t['refId']} · {t['legendFormat']}\n{t['expr']}")
        texto+=['```','','</details>','']
    texto+=['## Diferencias de presentación y selección','',
            '- Debian 5–8 filtra por origen y grupo. Con Todos y el único cAdvisor equivale al ranking y al histórico anteriores. La selección de contenedores sigue afectando al histórico, sin limitar el top del grupo. La leyenda completa está en el tooltip y el detalle se abre desde las barras.',
            '- Debian 9 y Proxmox 8 conservan las dos consultas de recogida de cada vista en forma de cronología. La tabla de Proxmox enlaza por nombre y entrega uso y asignación en bytes con unidades IEC automáticas.',
            '- Energía conserva todas las expresiones RAPL originales y sus ajustes de cálculo. La cabecera 12 es una fila nativa con el margen interpolado. El panel 6 conserva las barras y su intervalo UTC, con origen visual en cero. Véase la [regresión numérica](energia.md).',
            '', '## Catálogo de métricas por dashboard','',
            'Las plantillas siguientes usan Prometheus. La vista adicional [Archivo energético](archivo.md) se materializa desde SQLite y no tiene consultas dinámicas. El [Resumen con Kuma](../propuestas/activar_kuma.py) conserva los ID de la plantilla y suma diez paneles con consultas reutilizadas de Disponibilidad. Cada enlace abre la especificación, incluidos filtros, unidades, variables, textos y rutas. Las familias se extraen de los selectores de cada JSON.','']
    for uid,d in nuevos.items():
        key=uid.removeprefix('homelab-')
        sub=CARPETA if (BASE/CARPETA/(key+'.json')).exists() else 'opcionales'
        metricas=sorted(set(re.findall(r'\b([a-z][a-zA-Z0-9_]+)\{',json.dumps(d))))
        variables=', '.join(v['name'] for v in d['templating']['list']) or 'solo tiempo'
        total=sum(len(p.get('targets',[])) for p in d['panels'])
        texto+=['### ['+d['title']+'](../'+sub+'/'+key+'.json)','',
                f'{total} consultas · {variables}.','',', '.join('`'+m+'`' for m in metricas)+'.','']
    return '\n'.join(texto)


if __name__=='__main__':
    ruta=BASE/'docs/matriz.md'
    texto=catalogo()
    if '--actualizar' in sys.argv:
        ruta.write_text(texto)
    assert ruta.read_text()==texto, 'Revisar el catálogo y actualizar la matriz'
    print('Inventario, UID, cuadrícula, enlaces, fuentes y matriz correctos')
