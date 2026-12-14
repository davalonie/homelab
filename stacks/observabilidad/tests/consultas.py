"""Evalúa los destinos PromQL sin guardar muestras ni etiquetas.

En el laboratorio usa el proxy de Grafana. Para ejecutar junto a Prometheus,
genera primero el lote en local y pasa el JSON por entrada estándar (--stdin).
"""
import argparse
import json
import math
import os
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError

BASE = Path(globals().get("__file__", ".")).resolve().parent.parent
RANGOS = [900, 3600, 21600, 86400, 604800, 1209600]


def consultas(opcionales):
    carpetas = ['grafana/dashboards'] + (['opcionales'] if opcionales else [])
    for carpeta in carpetas:
        for ruta in sorted((BASE / carpeta).glob('*.json')):
            for panel in json.loads(ruta.read_text())['panels']:
                for target in panel.get('targets', []):
                    yield [f"{ruta.stem}/{panel['id']}/{target['refId']}", target['expr'],
                           target['range'], target.get('interval') == '1d']


def resolver(expr, segundos, servidor, invitado='.*', contenedor='.*', proyecto='.*'):
    paso = max(15, segundos // 600)
    cambios = {'$__range_s': str(segundos), '$__range': f'{segundos}s',
               '$__interval': f'{paso}s', '$__rate_interval': f'{max(60, paso+15)}s',
               '${tarifa:raw}': '0.20', '${margen:raw}': '10', '${montaje:regex}': '.*',
               '${invitado:regex}': invitado, '${contenedor:regex}': contenedor,
               '${motor:regex}': 'aplicaciones', '${servicio:regex}': '.*' if 'job="kuma"' in expr else 'video', '${disco:regex}': 'principal',
               '${proyecto:regex}': proyecto, '${servidor}': servidor}
    for clave, valor in cambios.items():
        expr = expr.replace(clave, valor)
    if '$' in expr:
        raise ValueError('Variable sin interpolar')
    return expr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exportar', action='store_true')
    parser.add_argument('--stdin', action='store_true')
    parser.add_argument('--opcionales', action='store_true')
    args = parser.parse_args()
    if args.exportar:
        print(json.dumps(list(consultas(args.opcionales))))
        return
    if args.stdin:
        import sys
        lote = json.load(sys.stdin)
        url = 'http://127.0.0.1:9090/api/v1/'
        fin = int(time.time()) - 90
    else:
        lote = list(consultas(args.opcionales))
        grafana = os.environ['URL']
        assert grafana.startswith('http://127.0.0.1:')
        url = grafana+'/api/datasources/proxy/uid/homelab-prometheus/api/v1/'
        fin = int(os.environ['FIN'])
    api = build_opener(ProxyHandler({}))

    def obtener(params, path='query'):
        with api.open(url+path+'?'+urlencode(params),timeout=10) as r:
            return json.load(r)['data']['result']

    servidor = obtener({'query':'up{job="cadvisor"}','time':fin})[0]['metric']['instance']
    errores = 0
    vistos = {}
    for segundos in RANGOS:
        vacios, cantidad, maxima = [], 0, 0
        inicio = time.monotonic()
        for nombre, expr, serie, diario in lote:
            rango = serie and segundos == 21600
            q = resolver(expr, segundos, servidor)
            key = q, rango
            if key not in vistos:
                params = dict(query=q, timeout='5s')
                if rango:
                    params.update(start=fin-(604800 if diario else segundos),end=fin,step=86400 if diario else 300)
                else:
                    params.update(time=fin)
                try:
                    datos = obtener(params,'query_range' if rango else 'query')
                    if not all(math.isfinite(float(x[1])) for r in datos for x in
                               (r['values'] if rango else [r['value']])):
                        raise ValueError('no finito')
                    vistos[key] = len(datos)
                except (HTTPError, ValueError) as e:
                    print('Error', nombre, segundos, str(e), flush=True)
                    errores += 1
                    continue
                cantidad += 1
                if args.stdin:
                    time.sleep(.09)
            maxima = max(maxima, vistos[key])
            if not vistos[key]:
                vacios.append(nombre)
        print(segundos, 's', len(lote), 'destinos', cantidad, 'consultas nuevas', maxima,
              'series máx.', round(time.monotonic()-inicio, 1), 's con pausas. Vacíos', vacios, flush=True)
    print(len(vistos), 'consultas distintas correctas.', errores, 'errores.')
    raise SystemExit(bool(errores))


if __name__ == '__main__':
    main()
