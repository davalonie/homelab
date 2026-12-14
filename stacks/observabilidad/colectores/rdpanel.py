"""Lector de nueve valores agregados de RD Panel para textfile de Node Exporter."""
import argparse
import math
import os
from pathlib import Path
import secrets
import subprocess
import time

NAMES = {'rdpanel_'+suffix for suffix in (
    'hbbs_up', 'hbbr_usage_up', 'presence_known_devices', 'presence_online_devices',
    'hbbr_relay_sessions', 'hbbr_relay_active_bytes', 'hbbr_relay_bandwidth_bits_per_second',
    'hbbr_usage_errors_total', 'hbbs_poll_errors_total')}
FOLDER = Path('/var/lib/prometheus/node-exporter')
# El intérprete y Docker se ejecutan dentro del invitado. El host no interpreta su salida.
READ = """
set -- $(docker ps --filter label=com.docker.compose.service=panel -q)
test "$#" -eq 1
docker exec "$1" wget -T 5 -qO- http://127.0.0.1:21114/metrics |
    awk 'NF==2 && $1 ~ /^rdpanel_[a-z_]+$/ {print $1, $2}'
"""


def parse(data):
    result = {}
    for line in data.splitlines():
        fields = line.split()
        if not fields or fields[0] not in NAMES:
            continue
        key,value = fields
        number = float(value)
        if key in result or not math.isfinite(number) or number < 0:
            raise ValueError('Muestra duplicada o inválida')
        if key.endswith('_up') and number not in (0,1):
            raise ValueError('Estado incorrecto')
        result[key] = number
    if set(result) != NAMES:
        raise ValueError('Faltan familias')
    return result


def read(guest):
    if not guest.isdecimal() or not 100 <= int(guest) <= 999999999:
        raise ValueError('Se requiere el número de invitado')
    raw = subprocess.check_output(['/usr/sbin/pct','exec',guest,'--','/bin/sh','-ec',READ],
                                  stderr=subprocess.DEVNULL,timeout=12)
    return parse(raw.decode('ascii'))


def render(result, stamp):
    lines = [f'homelab_rdpanel_success {int(bool(result))}',
             f'homelab_rdpanel_timestamp_seconds {stamp}']
    for key,value in sorted(result.items()):
        kind = 'counter' if key.endswith('_total') else 'gauge'
        lines.extend([f'# TYPE {key} {kind}',f'{key} {value}'])
    return '\n'.join(lines)+'\n'


def publish(text):
    directory = os.open(FOLDER,os.O_DIRECTORY|os.O_NOFOLLOW)
    temp = '.rdpanel-'+secrets.token_hex(8)
    try:
        meta = os.fstat(directory)
        if meta.st_uid != 0 or meta.st_mode & 0o022:
            raise ValueError('Se requiere directorio de confianza')
        fd = os.open(temp,os.O_CREAT|os.O_WRONLY|os.O_EXCL,0o600,dir_fd=directory)
        try:
            with os.fdopen(fd,'w') as stream:
                stream.write(text)
                stream.flush()
                os.fchmod(fd,0o644)
            os.replace(temp,'homelab_rdpanel.prom',src_dir_fd=directory,dst_dir_fd=directory)
        finally:
            try:
                os.unlink(temp,dir_fd=directory)
            except FileNotFoundError:
                pass
    finally:
        os.close(directory)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('invitado')
    parser.add_argument('--comprobar',action='store_true')
    args=parser.parse_args()
    try:
        result=read(args.invitado)
    except (ValueError, OSError, subprocess.SubprocessError):
        result={}
    if not args.comprobar:
        publish(render(result,int(time.time())))
    if not result:
        raise SystemExit('Lectura incompleta de RD Panel')
    print(len(result),'métricas agregadas')
