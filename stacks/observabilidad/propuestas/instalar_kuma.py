#!/usr/bin/env python3
"""Primera activación desde el directorio del stack con el Compose de 90 días."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

from fuente_kuma import compose, leer, monitores, trabajo, verificar

CONFIG = Path('compose.yaml')
SECRET = Path('secrets/kuma_scrape')
DOCKER = ['docker','compose']


def docker(*args, stdin=None):
    return subprocess.check_output([*DOCKER,*args], text=True, input=stdin).strip()


def status(endpoint):
    with build_opener(ProxyHandler({})).open('http://127.0.0.1:9090/api/v1/'+endpoint,timeout=8) as r:
        return json.load(r)['data']


def validate(count):
    policy = status('status/flags')
    if policy['storage.tsdb.retention.time'] != '90d' or policy['storage.tsdb.retention.size'] != '4GiB':
        raise ValueError('Revisar la retención activa')
    targets = status('targets?state=active')['activeTargets']
    return len(targets)==count and all(t['health']=='up' for t in targets)


def volume():
    container = docker('ps','-q','prometheus')
    fmt = '{{range .Mounts}}{{if eq .Destination "/prometheus"}}{{.Source}}{{end}}{{end}}'
    path = subprocess.check_output(['docker','inspect','-f',fmt,container],text=True).strip()
    if not path or not Path(path).is_dir():
        raise ValueError('Volumen de Prometheus no identificado')
    return path


def restart():
    docker('up','-d','--wait','--wait-timeout','90','--no-deps','--force-recreate','--pull','never','prometheus')


def run(aliases, apply=False):
    if (CONFIG.is_symlink() or SECRET.exists() or SECRET.is_symlink() or
            Path('secrets').is_symlink() or Path('secrets').stat().st_mode & 0o077):
        raise ValueError('Revisar ficheros de destino y permisos')
    previous = CONFIG.read_bytes()
    proposed = compose(previous.decode())
    current = monitores(*leer(), aliases)
    job = trabajo(current, aliases)
    if not validate(4):
        raise ValueError('Se requieren los cuatro destinos iniciales accesibles')
    source = volume()
    normal = json.loads(docker('config','--format','json'))
    with tempfile.TemporaryDirectory(dir='.',prefix='.revision-') as name:
        work = Path(name)
        new = work/'compose.yaml'
        new.write_text(proposed)
        modified = json.loads(docker('--project-directory',str(Path.cwd()),'-f',str(new),'config','--format','json'))
        if normal['services']['prometheus'].get('secrets'):
            raise ValueError('La configuración de base ya usa secretos de Prometheus')
        modified['services']['prometheus'].pop('secrets')
        for k in ('kuma_metrics','kuma_scrape'):
            modified['secrets'].pop(k)
        active = modified['configs']['prometheus']['content']
        modified['configs']['prometheus']['content'] = active.replace('scrape_config_files: [/run/secrets/kuma_scrape]\n','')
        if modified != normal:
            raise ValueError('Hay diferencias no previstas en la definición efectiva de Compose')
        for doc in (job, active):
            docker('exec','-T','prometheus','promtool','check','config','--syntax-only','/dev/stdin',stdin=doc)
        print(len(current),'sondas validadas. Compose y promtool correctos.',flush=True)
        if not apply:
            return
        backup = Path(tempfile.mkdtemp(dir='/root',prefix='prometheus-antes-kuma.'))
        shutil.copy2(CONFIG, backup/'compose.yaml')
        (backup/'aliases.json').write_text(json.dumps(aliases))
        print('Reversión en',backup,flush=True)
        if CONFIG.read_bytes()!=previous or (backup/'compose.yaml').read_bytes()!=previous:
            raise ValueError('Compose ha cambiado durante la revisión')
        shutil.copymode(CONFIG,new)
        with SECRET.open('x') as out:
            out.write(job)
        SECRET.chmod(0o444)
        try:
            os.replace(new,CONFIG)
            restart()
            if volume()!=source:
                raise ValueError('Volumen inesperado')
            for i in range(32):
                if validate(5):
                    try:
                        counts = verificar(monitores(*leer(), aliases), aliases)
                    except ValueError:
                        pass  # Un cambio de estado puede tardar un intervalo en llegar.
                    else:
                        print('Cinco destinos disponibles y estados coincidentes.', counts)
                        return
                time.sleep(5)
            raise TimeoutError('No se pudo contrastar la fuente')
        except BaseException:
            if CONFIG.read_text() == proposed:
                shutil.copy2(backup/'compose.yaml',new)
                os.replace(new, CONFIG)
                restart()
                if volume()!=source:
                    raise RuntimeError('Revisar el volumen tras revertir')
                for i in range(20):
                    if validate(4):
                        print('Recuperados Compose de 90 días y cuatro destinos.')
                        break
                    time.sleep(5)
                else:
                    raise RuntimeError('Revisar los destinos tras revertir')
            if CONFIG.read_bytes()==previous and SECRET.read_text()==job:
                SECRET.rename(backup/'kuma_scrape')
            raise


if __name__ == '__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--alias',type=Path,required=True)
    parser.add_argument('--aplicar',action='store_true',help='Recrear solo Prometheus, con autorización previa')
    opts=parser.parse_args()
    run(json.loads(opts.alias.read_text()),opts.aplicar)
