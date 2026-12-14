#!/usr/bin/env python3
"""Publica solamente el informe de energía preparado por el usuario del archivo."""
import json
import os
from pathlib import Path
import stat
import tempfile

TARGET = Path('/opt/homelab/stacks/observabilidad/grafana/dashboards/historico.json')
SOURCE = Path('/var/lib/rapl/historico.json')
UID = 'homelab-historico'


def publish(source, target):
    if target.resolve() != target.absolute() or source.resolve() != source.absolute():
        raise ValueError('Ruta con enlace simbólico')
    if target.exists() and json.loads(target.read_bytes()).get('uid') != UID:
        raise ValueError('El destino corresponde a otra vista')
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise ValueError('Se requiere un archivo ordinario sin enlaces')
        raw = f.read(2**20 + 1)
    if len(raw) > 2**20:
        raise ValueError('Revisar el crecimiento de la vista')
    data = json.loads(raw)
    if data['uid'] != UID or not data['panels']:
        raise ValueError('Vista inesperada')
    for panel in data['panels']:
        cells = panel['panels'] if panel['type'] == 'row' else [panel]
        if any(cell['type'] != 'text' or cell['options']['mode'] != 'markdown' for cell in cells):
            raise ValueError('Se requieren tablas de texto')
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.rapl-', delete=False) as temp:
        try:
            temp.write(raw)
            temp.flush()
            os.fchmod(temp.fileno(), 0o644)
            os.fsync(temp.fileno())
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)


if __name__ == '__main__':
    publish(SOURCE, TARGET)
