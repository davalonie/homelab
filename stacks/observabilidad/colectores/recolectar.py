#!/usr/bin/env python3
"""Lectores locales opcionales de Docker y SMART para textfile de Node Exporter."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time


# Proyección explícita. Ni variables de entorno ni mensajes de healthchecks.
INSPECT = """[
{{json .Id}},{{json .State.Status}},{{json .State.StartedAt}},{{json .RestartCount}},
{{with index .State "Health"}}{{json .Status}}{{else}}null{{end}},
{{json .HostConfig.NanoCpus}},{{json .HostConfig.CpuQuota}},{{json .HostConfig.CpuPeriod}},
{{json .HostConfig.Memory}},{{json .HostConfig.NetworkMode}},{{json .NetworkSettings.SandboxID}},
{{with .Config.Labels}}
{{json (index . "com.docker.compose.project")}},{{json (index . "com.docker.compose.service")}},
{{json (index . "com.docker.compose.container-number")}},{{json (index . "com.docker.compose.oneoff")}}
{{else}}null,null,null,null{{end}}]""".replace("\n", "")
ESTADOS = ("exited", "running", "paused", "restarting", "created", "dead", "removing")
SALUD = {"unhealthy": 0, "healthy": 1, "starting": 2, None: 3}
SOCKET = "/var/run/docker.sock"


def alias(texto):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", texto):
        raise ValueError("alias")
    return texto


def numero(n):
    if type(n) is not int or n < 0:
        raise ValueError("entero no negativo")
    return n


def guardar(ruta, texto, modo):
    with tempfile.NamedTemporaryFile(mode="w", dir=ruta.parent, delete=False) as tmp:
        try:
            tmp.write(texto)
            tmp.flush()
            os.fchmod(tmp.fileno(), modo)
            os.fsync(tmp.fileno())
            os.replace(tmp.name, ruta)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


class Metricas:
    def __init__(self, origen, etiquetas):
        self.origen = origen
        self.etiquetas = etiquetas
        self.series = defaultdict(list)

    def agregar(self, nombre, valor, extra=""):
        self.series[nombre].append(f"{{{self.etiquetas}{extra}}} {valor}\n")

    def texto(self):
        lineas = []
        for nombre, filas in sorted(self.series.items()):
            metrica = f"homelab_{self.origen}_{nombre}"
            tipo = "counter" if nombre.endswith("_total") else "gauge"
            lineas.append(f"# HELP {metrica} {nombre.replace('_', ' ')} ({self.origen}).\n")
            lineas.append(f"# TYPE {metrica} {tipo}\n")
            lineas.extend(metrica + fila for fila in filas)
        return "".join(lineas)


def cli(*args):
    return subprocess.run(
        ["/usr/bin/docker", "--host", "unix://" + SOCKET, "container", *args],
        env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"},
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=12, check=True
    ).stdout.splitlines()


def inventario():
    ids = cli("ls", "--all", "--quiet", "--no-trunc")
    if len(ids) > 256 or any(not re.fullmatch("[a-f0-9]{64}", i) for i in ids):
        raise ValueError("inventario")
    filas = [json.loads(fila) for fila in cli("inspect", "--format", INSPECT, *ids)] if ids else []
    if sorted(ids) != sorted(fila[0] for fila in filas):
        raise ValueError("inventario incompleto")
    return filas


class Motor(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def estadisticas(identidad):
    # La salida formateada de docker stats redondea bytes y mezcla las interfaces.
    with closing(Motor("localhost", timeout=2)) as motor:
        motor.request("GET", f"/v1.44/containers/{identidad}/stats?stream=false&one-shot=true")
        respuesta = motor.getresponse()
        if respuesta.status != 200:
            raise OSError("sin estadísticas")
        return json.loads(respuesta.read(1 << 20))


def dispositivo_io(dispositivos, raiz=Path("/sys/dev/block")):
    """Una capa ya es inequívoca. Para varias, exigir una única raíz física medida."""
    if len(dispositivos) == 1:
        return next(iter(dispositivos))
    if not dispositivos or len(dispositivos) > 64:
        return None

    # LVM thin puede repetir los bytes en el volumen, el pool, los datos y el disco.
    # No sumar capas ni elegir por tamaño o por coincidencia de contadores.
    try:
        nodos = {}
        for dev in dispositivos:
            if any(type(n) is not int or n < 0 for n in dev):
                return None
            nodos[dev] = (raiz / f"{dev[0]}:{dev[1]}").resolve(strict=True)
        pendientes = list(nodos.values())
        vistos, discos = set(), set()
        while pendientes:
            nodo = pendientes.pop()
            if nodo in vistos:
                continue
            vistos.add(nodo)
            if len(vistos) > 128:
                return None
            if (nodo / "partition").is_file():
                pendientes.append(nodo.parent)
                continue
            capas = list((nodo / "slaves").iterdir())
            if capas:
                pendientes.extend(capa.resolve(strict=True) for capa in capas)
            elif (nodo / "device").is_dir():
                discos.add(nodo)
            else:
                return None
        if len(discos) == 1:
            return next((dev for dev, nodo in nodos.items() if nodo in discos), None)
    except (OSError, RuntimeError):
        # Un montaje parcial de sysfs no debe hacer desaparecer CPU, RAM o red.
        return None
    return None


def discos_montados(montajes, raiz=Path("/sys/dev/block"), tabla=Path("/proc/self/mountinfo")):
    """Solo discos directos de la VM. No acceder al contenido del HDD ni sumar capas."""
    if not montajes:
        return {}
    if not isinstance(montajes, dict) or montajes.keys() - {"nvme", "hdd"}:
        raise ValueError("alias de disco")
    try:
        filas = [linea.split() for linea in tabla.read_text().splitlines()]
        discos = {}
        for alias_disco, ruta in montajes.items():
            candidatos = {f[2] for f in filas if f[4] == ruta and f[3] == "/"}
            if not candidatos:
                continue
            if len(candidatos) != 1:
                return {}
            nodo = (raiz / candidatos.pop()).resolve(strict=True)
            if (nodo / "partition").is_file():
                nodo = nodo.parent
            if not (nodo / "device").is_dir() or any((nodo / "slaves").iterdir()):
                return {}
            mayor, menor = map(int, (nodo / "dev").read_text().split(":"))
            if (mayor, menor) in discos:
                return {}
            discos[mayor, menor] = alias_disco
        return discos
    except (OSError, RuntimeError, ValueError, IndexError):
        return {}


def consumo(stats, propia, discos=None):
    datos = {}
    cpu = stats.get("cpu_stats", {}).get("cpu_usage", {})
    if "total_usage" in cpu:
        datos["cpu_seconds_total"] = numero(cpu["total_usage"])
    memoria = stats.get("memory_stats", {})
    if "usage" in memoria:
        datos["memory_bytes"] = numero(memoria["usage"])
    io = stats.get("blkio_stats", {}).get("io_service_bytes_recursive") or []
    activos = [fila for fila in io if fila["op"].lower() in ("read", "write")]
    dispositivos = {(fila["major"], fila["minor"]) for fila in activos}
    if not discos or not dispositivos.issubset(discos):
        # LVM o topología desconocida. Mantener el criterio de una única raíz medida.
        unico = dispositivo_io(dispositivos)
        dispositivos = {unico} if unico is not None else set()
    for op, prefijo in (("read", "read"), ("write", "written")):
        valores = {}
        for dev in dispositivos:
            filas = [f for f in activos if (f["major"], f["minor"]) == dev and f["op"].lower() == op]
            if len(filas) == 1:
                valores[dev] = numero(filas[0]["value"])
        if valores and len(valores) == len(dispositivos):
            nombre = prefijo + "_bytes_total"
            datos[nombre] = sum(valores.values())
            for dev, valor in valores.items():
                if discos and dev in discos:
                    datos[discos[dev] + "_" + nombre] = valor
    # Se omiten túneles, loopback, espacios compartidos y enlaces ambiguos.
    enlaces = [v for k, v in (stats.get("networks") or {}).items() if re.fullmatch("eth[0-9]+", k)]
    if propia and len(enlaces) == 1:
        for clave, prefijo in (("rx_bytes", "receive"), ("tx_bytes", "transmit")):
            if clave in enlaces[0]:
                datos[prefijo + "_bytes_total"] = numero(enlaces[0][clave])
    return datos


def ciclo(antes, identidad, inicio, reinicios):
    huella = hashlib.sha256(identidad.encode()).hexdigest()
    recreado = bool(antes and antes["huella"] != huella)
    mismo = bool(antes and not recreado)
    reinicio = mismo and antes["inicio"] != inicio and not antes["inicio"].startswith("0001-")
    nuevos = max(int(reinicio), reinicios - antes["docker"]) if mismo else 0
    return {
        "huella": huella, "inicio": inicio, "docker": reinicios,
        "restarts_total": antes.get("restarts_total", 0) + nuevos,
        "recreations_total": antes.get("recreations_total", 0) + int(recreado),
        "ultimos": antes.get("ultimos", {}) if mismo and not reinicio else {},
        "acumulados": antes.get("acumulados", {}),
    }


def capturar(claves, remoto=False, discos=None):
    """Proyectar la lectura en origen. Los índices remiten al catálogo de confianza."""
    indices = {k: i for i, k in enumerate(claves)}
    espacios = set()
    muestras = []
    for fila in inventario():
        (identidad, status, inicio, reinicios, salud, nano, cuota, periodo, memoria,
         red, espacio, proyecto, servicio, numero_replica, temporal) = fila
        indice = indices.get(f"{proyecto}/{servicio}/{numero_replica}")
        if str(temporal).lower() == "true" or not all((proyecto, servicio, numero_replica)):
            indice = None
        if indice is None:
            muestras.append([None, status, salud])
            continue
        datos = {}
        if status == "running":
            propia = espacio and espacio not in espacios and red not in ("host", "none") and not red.startswith("container:")
            if propia:
                espacios.add(espacio)
            try:
                datos = consumo(estadisticas(identidad), propia, discos)
            except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError):
                datos = {}
        if remoto:
            identidad = hashlib.sha256(identidad.encode()).hexdigest()
        muestras.append([indice, status, salud, identidad, inicio, reinicios, nano,
                         cuota, periodo, memoria, datos])
    return muestras


def docker(config, estado, salida, muestras=None):
    catalogo = {}
    for clave, par in config["catalogo"].items():
        proyecto, servicio = map(alias, par)
        catalogo[clave] = f',proyecto="{proyecto}",servicio="{servicio}"'
    if not catalogo or len(set(catalogo.values())) != len(catalogo):
        raise ValueError("catálogo ambiguo")
    previo = json.loads(estado.read_text()) if estado.exists() else {}
    siguiente = {k: v for k, v in previo.items() if k in catalogo.values()}
    if muestras is None:
        muestras = capturar(catalogo, discos=discos_montados(config.get("discos_io")))
    estados = Counter(fila[1] for fila in muestras)
    sondas = Counter(fila[2] for fila in muestras if fila[1] == "running")
    if estados.keys() - set(ESTADOS) or sondas.keys() - SALUD.keys():
        raise ValueError("estado desconocido")
    for estado_motor in ESTADOS:
        salida.agregar(estado_motor, estados[estado_motor])
    for salud in SALUD:
        salida.agregar(salud or "unchecked", sondas[salud])
    vistos = set()
    etiquetas_por_indice = list(catalogo.values())
    for fila in muestras:
        if fila[0] is None:
            continue
        (indice, status, salud, identidad, inicio, reinicios, nano, cuota, periodo, memoria, datos) = fila
        etiquetas = etiquetas_por_indice[indice]
        if etiquetas in vistos:
            raise ValueError("réplica ambigua")
        vistos.add(etiquetas)
        actual = ciclo(previo.get(etiquetas, {}), identidad, inicio, numero(reinicios))
        siguiente[etiquetas] = actual
        salida.agregar("state", ESTADOS.index(status), etiquetas)
        salida.agregar("health", SALUD[salud] if status == "running" else 3, etiquetas)
        for nombre in ("restarts_total", "recreations_total"):
            salida.agregar(nombre, actual[nombre], etiquetas)
        limite = numero(nano) / 1e9 if nano else max(0, cuota) / (numero(periodo) or 100000)
        salida.agregar("cpu_limit_cores", limite, etiquetas)
        salida.agregar("memory_limit_bytes", numero(memoria), etiquetas)
        if status != "running":
            actual["ultimos"] = {}
            continue
        salida.agregar("stats_success", int(bool(datos)), etiquetas)
        anteriores = actual["ultimos"]
        actual["ultimos"] = {}
        for nombre, valor in datos.items():
            if nombre.endswith("_total"):
                # Sumar solo incrementos observados en el mismo arranque.
                delta = max(0, valor - anteriores.get(nombre, valor))
                actual["ultimos"][nombre] = valor
                valor = actual["acumulados"].get(nombre, 0) + delta
                actual["acumulados"][nombre] = valor
                if nombre == "cpu_seconds_total":
                    valor /= 1e9
            salida.agregar(nombre, valor, etiquetas)
    salida.agregar("containers", len(muestras))
    salida.agregar("unmapped", len(muestras) - len(vistos))
    guardar(estado, json.dumps(siguiente), 0o600)


def nvme(config, salida):
    disco = config["dispositivo"]
    if not re.fullmatch(r"/dev/nvme[0-9]+n[0-9]+", disco):
        raise ValueError("se requiere un namespace NVMe")
    cmd = subprocess.run(
        ["/usr/sbin/smartctl", "-j", "-q", "noserial", "-i", "-H", "-A", disco], timeout=15,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False
    )
    if cmd.returncode < 0 or cmd.returncode & 7:
        raise OSError("lectura SMART incompleta")
    datos = json.loads(cmd.stdout)
    ok = datos["smart_status"]["passed"]
    if not isinstance(ok, bool):
        raise ValueError("sin estado SMART")
    salud = datos["nvme_smart_health_information_log"]
    salida.agregar("healthy", int(ok and not cmd.returncode & 8))
    for clave, metrica in (("percentage_used", "percentage_used"), ("available_spare", "available_spare_percent"),
                           ("critical_warning", "critical_warning"), ("media_errors", "media_errors_total")):
        if clave in salud:
            salida.agregar(metrica, numero(salud[clave]))
    if "bytes" in datos.get("user_capacity", {}):
        salida.agregar("capacity_bytes", numero(datos["user_capacity"]["bytes"]))
    if type(salud.get("temperature")) is int:
        salida.agregar("temperature_celsius", salud["temperature"])


def ejecutar(origen, config, estado, destino):
    clave = "motor" if origen == "docker" else "disco"
    etiquetas = f'{clave}="{alias(config[clave])}"'
    salida = Metricas(origen, etiquetas)
    try:
        if origen == "docker":
            docker(config, estado, salida)
        else:
            nvme(config, salida)
        exito = 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        # No publicar errores crudos, campos privados ni éxitos de la ronda anterior.
        salida = Metricas(origen, etiquetas)
        exito = 0
    salida.agregar("timestamp_seconds", int(time.time()))
    salida.agregar("success", exito)
    guardar(destino, salida.texto(), 0o640)
    return 1 - exito


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origen", choices=("docker", "nvme"))
    parser.add_argument("config", type=Path)
    parser.add_argument("destino", type=Path)
    parser.add_argument("--estado", type=Path)
    args = parser.parse_args()
    if args.origen == "docker" and not args.estado:
        parser.error("Docker requiere --estado")
    os.umask(0o077)
    try:
        config = json.loads(args.config.read_text())
        with args.destino.with_suffix(".lock").open("a") as bloqueo:
            fcntl.flock(bloqueo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return ejecutar(args.origen, config, args.estado, args.destino)
    except Exception:
        print("Error de configuración, bloqueo o publicación del colector", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
