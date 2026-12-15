"""Verifica los tres lectores textfile sin mostrar etiquetas privadas ni acceder a sus credenciales."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler

PILOTS = {
    'rustdesk': ('proxmox', 'rdpanel', 150),
    'motores': ('debian', 'docker', 180),
    'nvme': ('proxmox', 'nvme', 2100),
}


def dashboard(name):
    root = Path(__file__).resolve().parents[1]
    if name == 'rustdesk':
        sys.path.insert(0, str(root))
        from colectores.vista_rdpanel import build
        return build()
    return json.loads((root/'opcionales'/(name+'.json')).read_text())


def validar_reserva(estados, sin_catalogo, replicas, reserva):
    # Mismo orden que ESTADOS en el lector. Comprobar también estados no activos.
    if sin_catalogo != int(reserva):
        raise ValueError('Revisar el catálogo de réplicas')
    if any(v not in range(len(estados)) for v in replicas):
        raise ValueError('Estado de réplica inválido')
    for i, total in enumerate(estados):
        if total != replicas.count(i) + int(i == 0 and reserva):
            raise ValueError('El contenedor sin catálogo debe estar detenido o hay estados discordantes')


def check(name, spec, live, docker_local=False, motor=None, reserva=False):
    if reserva and not (docker_local and motor):
        raise ValueError('Seleccionar expresamente el motor con la reserva comprobada')
    if motor is not None and (not docker_local or not re.fullmatch('[a-z][a-z0-9_-]{0,31}', motor)):
        raise ValueError('Se requiere un alias válido y el canal Docker local')
    if docker_local and name != "motores":
        raise ValueError("El canal local solo admite el lector Docker")
    host, source, max_age = PILOTS[name]
    if spec['uid'] != 'homelab-'+name:
        raise ValueError('UID incorrecto')
    if live:
        base = 'http://127.0.0.1:9090/api/v1/'
        end = int(time.time()) - 2
    else:
        url = os.environ['URL']
        if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+', url):
            raise ValueError('Laboratorio local obligatorio')
        base = url+'/api/datasources/proxy/uid/homelab-prometheus/api/v1/'
        end = int(os.environ['FIN'])
    api = build_opener(ProxyHandler({}))

    def query(expr):
        with api.open(base+'query?'+urlencode(dict(query=expr, time=end, timeout='5s')), timeout=8) as r:
            response = json.load(r)
        if response['status'] != 'success' or response.get('warnings'):
            raise ValueError('Evaluación incompleta')
        rows = response['data']['result']
        for row in rows:
            if not math.isfinite(float(row['value'][1])):
                raise ValueError('Resultado sin valor finito')
        if live:
            time.sleep(.09)
        return rows

    def unique(expr):
        result, = query(expr)
        return float(result['value'][1])

    sel = '{job="node",host="'+host+'"}'
    if docker_local:
        sel = '{job="docker-local"}'
    if unique('up'+sel) != 1 or not 0 <= unique('time()-timestamp(up'+sel+')') <= (90 if docker_local else 45):
        raise ValueError('Falta una recogida reciente del agente')
    if live and unique('node_textfile_scrape_error'+sel) != 0:
        raise ValueError('Fallo al leer textfile')
    if docker_local:
        motor = motor or ('central' if live else 'metricas')
        sel = sel[:-1] + ',motor="' + motor + '"}'
    prefix = 'homelab_'+source+'_'
    age = unique('time()-'+prefix+'timestamp_seconds'+sel)
    if not 0 <= age < max_age or unique(prefix+'success'+sel) != 1:
        raise ValueError('Fallo de lectura o muestra caducada')

    pattern = prefix+'.*' + ('|rdpanel_.*' if source == 'rdpanel' else '')
    series = query(sel[:-1]+',__name__=~"'+pattern+'"}')
    allowed = {'__name__', 'host', 'instance', 'job'}
    if name == 'motores':
        allowed.update(('motor','proyecto','servicio'))
    if name == 'nvme':
        allowed.add('disco')
    if any(set(s['metric']) - allowed for s in series):
        raise ValueError('Hay etiquetas no previstas')
    if name in ('rustdesk','nvme') and len(series) != {'rustdesk':11,'nvme':9}[name]:
        raise ValueError('Revisar el catálogo de métricas del lector')
    values = {}
    optional = set()
    if name == 'motores':
        def count(s):
            return unique(prefix+s+sel)
        total = count('containers')
        estados = [count(k) for k in ('exited','running','paused','restarting','created','dead','removing')]
        if total != sum(estados):
            raise ValueError('Revisar recuento de estados')
        if count('running') != sum(count(k) for k in ('healthy','unhealthy','starting','unchecked')):
            raise ValueError('Revisar recuento de salud')
        replicas = query(prefix+'state'+sel)
        sin_catalogo = count('unmapped')
        if len(replicas)+sin_catalogo != total:
            raise ValueError('Revisar el catálogo de réplicas')
        if live or reserva:
            validar_reserva(estados, sin_catalogo, [float(r['value'][1]) for r in replicas], reserva)
        for s in series:
            if any(not re.fullmatch('[a-z][a-z0-9_-]{0,31}', s['metric'][k])
                   for k in ('motor','proyecto','servicio') if k in s['metric']):
                raise ValueError('Alias no válido')
        active_rows = [r for r in replicas if float(r['value'][1]) == 1]
        if not active_rows or not 0 <= estados[1] - len(active_rows) <= sin_catalogo:
            raise ValueError('Inventario de réplicas activas incompleto')
        stats = query(prefix+'stats_success'+sel)
        def by_replica(rows):
            indexed = {(r['metric']['motor'], r['metric']['proyecto'], r['metric']['servicio']):
                       float(r['value'][1]) for r in rows}
            if len(indexed) != len(rows):
                raise ValueError('Más de una muestra por réplica')
            return indexed

        if by_replica(stats) != {key:1 for key in by_replica(active_rows)}:
            raise ValueError('Faltan estadísticas de réplicas activas')
        states = by_replica(replicas)
        health = by_replica(query(prefix+'health'+sel))
        if states.keys() != health.keys() or any(v not in (0,1,2,3) for v in health.values()):
            raise ValueError('Estados de salud incompletos')
        expected = {key:health[key] if state == 1 else 4 for key,state in states.items()}
        usage = {key:1 if state == 1 else 2 for key,state in states.items()}
        active = active_rows[0]
        values = {k:active['metric'][k] for k in ('motor','proyecto','servicio')}
        # Los contenedores sin cuotas y las redes compartidas pueden carecer de estas series.
        for ref, suffix in [('11B','cpu_limit_cores'),('12B','memory_limit_bytes'),
                            ('13A','receive_bytes_total'),('13B','transmit_bytes_total'),
                            ('14A','read_bytes_total'),('14B','written_bytes_total')]:
            if not any(s['metric']['__name__'] == prefix+suffix
                       and all(s['metric'].get(k) == v for k,v in values.items())
                       and (ref not in ('11B','12B') or float(s['value'][1]) > 0)
                       for s in series):
                optional.add(ref)
        print('Contenedores',int(total),'activos',int(estados[1]),'sin catálogo',int(sin_catalogo),'proyectos',
              len({r['metric']['proyecto'] for r in replicas}))
    elif name == 'rustdesk':
        if unique('rdpanel_hbbs_up'+sel) != 1 or unique('rdpanel_hbbr_usage_up'+sel) != 1:
            raise ValueError('Revisar el sondeo de ID y relay antes de dar el alta')
        if unique('rdpanel_presence_known_devices'+sel) < unique('rdpanel_presence_online_devices'+sel):
            raise ValueError('Recuentos de presencia incompatibles')
    elif name == 'nvme':
        values['disco'] = next(s['metric']['disco'] for s in series)
        if not re.fullmatch('[a-z][a-z0-9_-]{0,31}', values['disco']):
            raise ValueError('Alias de disco no válido')
    empty = []
    queries = 0
    boundaries = 0
    for panel in spec['panels']:
        for target in panel.get('targets',[]):
            expr = target['expr']
            if name == 'motores' and panel['id'] in (8,16,20):
                all_replicas = expr.replace('${motor:regex}',values['motor'])
                all_replicas = all_replicas.replace('${proyecto:regex}','.*').replace('${servicio:regex}','.*')
                if by_replica(query(all_replicas)) != (usage if panel['id'] == 20 else expected):
                    raise ValueError('Sonda o actividad incorrecta en el panel '+str(panel['id']))
            for key, value in values.items():
                expr = expr.replace('${'+key+':regex}',value)
            if '$' in expr:
                raise ValueError('Filtro sin resolver')
            rows = query(expr)
            queries += 1
            ref = str(panel['id'])+target['refId']
            if not rows:
                empty.append(ref)
            if len(rows) > 1 and not (name == 'motores' and panel['id'] == 16):
                raise ValueError('Series duplicadas en '+ref)
            if not live:
                # Mantener las series disponibles. Desplazar solo el reloj del indicador
                # evita falsos positivos por la desaparición natural de muestras antiguas.
                age_panel = (name, panel['id']) in {('motores',21),('nvme',12)}
                for elapsed in (max_age-1, max_age):
                    shifted = query(expr.replace('time()', f'(time()+{elapsed})'))
                    boundaries += 1
                    if age_panel:
                        if len(shifted) != 1 or float(shifted[0]['value'][1]) != elapsed:
                            raise ValueError('Edad incorrecta en '+ref)
                    elif shifted != (rows if elapsed < max_age else []):
                        raise ValueError('Caducidad incorrecta en '+ref)
    print(name, len(series),'series, edad',int(age),'s,',queries,'consultas. Vacíos',empty)
    if boundaries:
        print('Comprobaciones del límite de antigüedad', boundaries)
    if set(empty) != (optional if live or docker_local else set()):
        raise ValueError('La cobertura de los paneles difiere de las series disponibles')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vista', choices=PILOTS)
    parser.add_argument('--docker-local', action='store_true', help='Verificar la recogida privada del LXC central')
    parser.add_argument("--motor", help="Alias del lector del canal privado (por defecto central en vivo)")
    parser.add_argument("--reserva-detenida", action="store_true",
                        help="Exigir exactamente un contenedor sin catálogo en estado exited, verificado por el operador")
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--exportar',action='store_true')
    group.add_argument('--stdin',action='store_true',help='Lote revisado para Prometheus local')
    args = parser.parse_args()
    model = json.load(sys.stdin) if args.stdin else dashboard(args.vista)
    if args.exportar:
        print(json.dumps(model))
    else:
        check(args.vista, model, args.stdin, args.docker_local, args.motor, args.reserva_detenida)
