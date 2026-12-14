#!/usr/bin/env python3
"""Lee dos veces un corte fijo de los contadores. Datos comprimidos por stdout."""
import argparse
import gzip
import hashlib
import json
import math
import sys
import time
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler


def query(expr, end):
    params = urlencode(dict(query=expr, time=end, timeout='25s'))
    url = 'http://127.0.0.1:9090/api/v1/query?' + params
    with build_opener(ProxyHandler({})).open(url, timeout=30) as resp:
        data = json.load(resp)
    if data['status'] != 'success' or data.get('warnings'):
        raise RuntimeError('Consulta incompleta')
    return data['data']['result']


def selector(domain):
    return 'node_rapl_' + domain + '_joules_total{job="node",host="proxmox",path=~".*/intel-rapl:.*"}'


def samples(domain, end, days):
    result = query(f'{selector(domain)}[{days}d]', end)
    if len(result) != 1:
        raise ValueError(f'Se esperaba una sola serie de {domain}')
    values = result[0]['values']
    prev = 0
    for timestamp, value in values:
        if not (prev < timestamp <= end and math.isfinite(float(value)) and float(value) >= 0):
            raise ValueError('Muestra inválida o duplicada')
        prev = timestamp
    return values


def export(days, end):
    if not 1 <= days <= 100:
        raise ValueError('La ventana debe estar entre 1 y 100 días')
    data = {'end': end}
    for domain in ('package', 'dram'):
        values = samples(domain, end, days)
        if values != samples(domain, end, days):
            raise ValueError('El corte ha cambiado. Repite la exportación')
        data[domain] = values
    return gzip.compress(json.dumps(data, separators=(',', ':')).encode(), mtime=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dias', type=int, default=91)
    parser.add_argument('--fin', type=int, default=int(time.time()) - 30)
    args = parser.parse_args()
    buf = export(args.dias, args.fin)
    print(hashlib.sha256(buf).hexdigest()+'  rapl.json.gz', file=sys.stderr)
    sys.stdout.buffer.write(buf)
