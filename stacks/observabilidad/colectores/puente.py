"""Traslada instantáneas Docker filtradas entre dos LXC sin publicar sockets."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recolectar as lector

CONFIG = Path("/etc/homelab-docker-lxc")
ESTADO = Path("/var/lib/homelab-docker-lxc")
CONTADORES = {"cpu_seconds_total", "memory_bytes", "receive_bytes_total",
              "transmit_bytes_total", "read_bytes_total", "written_bytes_total"}
MAX_SERIES = 64
MAX_BYTES = 65536

# Programa fijo para el destino. Solo recibe texto Prometheus por la entrada estándar.
PUBLICAR = """
import grp, os, re, sys, tempfile
from pathlib import Path

motor = sys.argv[1]
base = Path('/var/lib/homelab-docker-textfile')
gid = grp.getgrnam('prometheus').gr_gid
st = base.lstat()
if (not re.fullmatch('[a-z][a-z0-9_-]{0,31}', motor)
        or (st.st_uid, st.st_gid, st.st_mode) != (0, gid, 0o40750)):
    raise ValueError()
contenido = sys.stdin.buffer.read(65537)
if not 0 < len(contenido) <= 65536:
    raise ValueError()
with tempfile.NamedTemporaryFile(dir=base, delete=False) as f:
    try:
        f.write(contenido)
        f.flush()
        os.fchown(f.fileno(), 0, gid)
        os.fchmod(f.fileno(), 0o640)
        os.fsync(f.fileno())
        os.replace(f.name, base / ('homelab_lxc_' + motor + '.prom'))
    finally:
        Path(f.name).unlink(missing_ok=True)
"""


def programa(catalogo):
    # Se envía el lector desde el host. Ningún código procede del invitado.
    fuente = Path(lector.__file__).read_text()
    return ('__name__ = "lector_lxc"\n' + fuente +
            f'\nprint(json.dumps(capturar({list(catalogo)!r}, remoto=True)))\n')


def validar(datos, catalogo):
    if len(datos) > MAX_BYTES:
        raise ValueError("lectura demasiado grande")
    filas = json.loads(datos)
    if type(filas) is not list or len(filas) > 256:
        raise ValueError("inventario")
    usados = set()
    for fila in filas:
        if type(fila) is not list or len(fila) not in (3, 11):
            raise ValueError("fila")
        indice, estado, salud = fila[:3]
        if estado not in lector.ESTADOS or salud not in lector.SALUD:
            raise ValueError("estado")
        if indice is None and len(fila) == 3:
            continue
        if type(indice) is not int or not 0 <= indice < len(catalogo) or indice in usados:
            raise ValueError("índice")
        usados.add(indice)
        huella, inicio, reinicios, nano, cuota, periodo, memoria, stats = fila[3:]
        if not re.fullmatch('[0-9a-f]{64}', huella) or not re.fullmatch('[0-9T:Z.+-]{1,40}', inicio):
            raise ValueError("identidad")
        if type(stats) is not dict or stats.keys() - CONTADORES or (estado != 'running' and stats):
            raise ValueError("estadísticas inesperadas")
        if type(cuota) is not int or not -1 <= cuota < 2**63:
            raise ValueError("cuota")
        for valor in (reinicios, nano, periodo, memoria, *stats.values()):
            if lector.numero(valor) >= 2**64:
                raise ValueError("contador")
    return filas


def ejecutar_lxc(numero, entrada, *args):
    orden = ["/usr/sbin/pct", "exec", str(numero), "--keep-env", "0", "--",
             "/usr/bin/python3", "-IB", *args]
    return subprocess.run(orden, input=entrada.encode(), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=True, timeout=18).stdout


def recoger(config, estado):
    etiquetas = f'motor="{lector.alias(config["motor"])}"'
    salida = lector.Metricas("docker", etiquetas)
    try:
        catalogo = config["catalogo"]
        lectura = ejecutar_lxc(config["origen"], programa(catalogo), "-")
        filas = validar(lectura, catalogo)
        # 15 comunes, 6 por réplica, stats_success y hasta 6 valores por activa.
        cantidad = 15 + sum(6 + (1 + len(f[10]) if f[1] == "running" else 0)
                            for f in filas if f[0] is not None)
        if cantidad > MAX_SERIES:
            raise ValueError("presupuesto de series")
        lector.docker(config, estado, salida, filas)
        exito = 1
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
        salida = lector.Metricas("docker", etiquetas)
        exito = 0
    salida.agregar("timestamp_seconds", int(time.time()))
    salida.agregar("success", exito)
    return salida.texto(), exito


def cargar(motor):
    ruta = CONFIG / (lector.alias(motor) + ".json")
    st = ruta.lstat()
    if st.st_uid != 0 or st.st_mode != 0o100600:
        raise ValueError("permisos")
    config = json.loads(ruta.read_text())
    if (motor != config["motor"] or motor in ("central", "vm")
            or config["origen"] == config["destino"]
            or not isinstance(config["catalogo"], dict)
            or any(type(config[k]) is not int or not 100 <= config[k] < 10**9
                   for k in ("origen", "destino"))):
        raise ValueError("configuración")
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motor")
    parser.add_argument("--comprobar", action="store_true")
    args = parser.parse_args()
    config = cargar(args.motor)
    if args.comprobar:
        # Simula el primer ciclo sin consumir ni actualizar el estado persistente.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            texto, exito = recoger(config, Path(tmp) / "estado")
            print("Series", texto.count("\nhomelab_"), "éxito", exito)
            return 1 - exito
    with (ESTADO / "lectura.lock").open("a") as bloqueo:
        fcntl.flock(bloqueo, fcntl.LOCK_EX)
        texto, exito = recoger(config, ESTADO / (args.motor + ".json"))
        ejecutar_lxc(config["destino"], texto, "-c", PUBLICAR, args.motor)
        return 1 - exito


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit("Fallo de configuración o entrega de métricas Docker")
