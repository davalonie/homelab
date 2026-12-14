#!/usr/bin/env python3
"""Instantánea local y sin etiquetas de la capacidad del LXC de observabilidad."""
import argparse
import grp
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.request import build_opener, ProxyHandler


def size(folder):
    # Espacio asignado, sin seguir enlaces ni acceder al contenido de los datos.
    return sum((Path(p)/f).lstat().st_blocks * 512
               for p, _, files in os.walk(folder) for f in files)


def storage(data):
    prom = data/'prometheus'
    blocks = []
    for path in prom.glob('*/meta.json'):
        if not re.fullmatch('[A-Z0-9]{26}', path.parent.name) or path.parent.is_symlink() or path.is_symlink():
            continue
        meta = json.loads(path.read_text())
        blocks.append((meta['minTime']/1000, meta['maxTime']/1000, size(path.parent)))
    blocks.sort()
    if not blocks or any(a >= b for a,b,_ in blocks) or any(
            x[1] > y[0] for x,y in zip(blocks, blocks[1:])):
        raise ValueError('Bloques ausentes o en compactación')
    # Últimos siete días, incluyendo el bloque que cruza la frontera.
    recent = [item for item in blocks if item[1] > blocks[-1][1] - 7*86400]
    days = sum(b-a for a,b,_ in recent)/86400
    rate = sum(n for _,_,n in recent)/days if days >= 0.5 else None
    d = dict(timestamp=int(time.time()), oldest=blocks[0][0], daily=rate, window=days,
             free=shutil.disk_usage(prom).free, head=size(prom/'wal')+size(prom/'chunks_head'))
    for key in ('prometheus','kuma','loki'):
        d[key] = size(data/key) if (data/key).is_dir() and not (data/key).is_symlink() else None
    return d


def save(path, data):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as f:
        try:
            json.dump(data, f, allow_nan=False)
            f.flush()
            if os.geteuid() == 0:
                os.fchown(f.fileno(), 0, grp.getgrnam('archivo-rapl').gr_gid)
            os.fchmod(f.fileno(), 0o640)
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=Path('/srv/homelab/observabilidad'))
    parser.add_argument('--salida', type=Path, required=True)
    opt = parser.parse_args()
    state = storage(opt.datos)
    api = build_opener(ProxyHandler({}))
    with api.open('http://127.0.0.1:9090/api/v1/status/flags', timeout=5) as response:
        flags = json.load(response)['data']
    state['policy'] = [flags['storage.tsdb.retention.time'],flags['storage.tsdb.retention.size']]
    save(opt.salida, state)
