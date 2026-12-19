"""Instantáneas de corta duración. Los certificados y el catálogo se gestionan fuera de Git."""

import hashlib
import json
import math
import os
import socketserver
import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import puente

sys.path.insert(0, str(Path(__file__).resolve().parent))

lector = puente.lector
LIMITE = 16384
BASE = Path("/var/lib/homelab-lotes")
SOCKET = Path("/run/homelab-lotes/entrada.sock")
DNS = (
    "total",
    "blocked",
    "cached",
    "forwarded",
    "unique_domains",
    "nxdomain",
    "servfail",
    "refused",
)


def version(claves):
    return hashlib.sha256(json.dumps(list(claves), separators=(",", ":")).encode()).hexdigest()


def dns(cifras, fecha):
    salida = lector.Metricas("pihole", 'servicio="pihole"')
    if cifras is not None:
        if not isinstance(cifras, dict) or set(cifras) != set(DNS) | {"frequency"}:
            raise ValueError()
        total = lector.numero(cifras["total"])
        for campo in DNS:
            n = lector.numero(cifras[campo])
            if n > total or n >= 2**53:
                raise ValueError()
            salida.agregar("queries" if campo == "total" else campo, n)
        freq = cifras["frequency"]
        if type(freq) not in (int, float) or not 0 <= freq < 1e9 or not math.isfinite(freq):
            raise ValueError()
        salida.agregar("queries_per_second", freq)
    salida.agregar("success", int(cifras is not None))
    salida.agregar("timestamp_seconds", fecha)
    return salida.texto()


def docker(cifras, fecha, config, estado):
    motor, claves = lector.alias(config["motor"]), config["catalogo"]
    salida = lector.Metricas("docker", f'motor="{motor}"')
    if cifras is not None:
        if set(cifras) != {"filas", "version"} or cifras["version"] != version(claves):
            raise ValueError()
        filas = puente.validar(json.dumps(cifras["filas"]).encode(), claves)
        for f in filas:
            if len(f) != (3 if f[0] is None else 11):
                raise ValueError()
        series = 15 + sum(
            6 + (1 + len(f[10]) if f[1] == "running" else 0) for f in filas if f[0] is not None
        )
        if series > puente.MAX_SERIES:
            raise ValueError()
        lector.docker(config, estado, salida, filas)
    salida.agregar("success", int(cifras is not None))
    salida.agregar("timestamp_seconds", fecha)
    return salida.texto()


def servicio(nombre, datos, fecha):
    """Solo el catálogo del receptor decide el formato y el fichero adicional."""
    if nombre == "mssql":
        import sql_canal

        if datos is None:
            return sql_canal.render({}, 0)
        if not isinstance(datos, str):
            raise ValueError()
        return sql_canal.render(sql_canal.parse(datos.encode("ascii")), fecha)
    if nombre == "rdpanel":
        import rdpanel

        valores = {}
        if datos is not None:
            if not isinstance(datos, dict) or set(datos) != rdpanel.NAMES:
                raise ValueError()
            if any(type(n) not in (int, float) for n in datos.values()):
                raise ValueError()
            valores = rdpanel.parse("\n".join(f"{k} {v}" for k, v in datos.items()))
        # Conservar la lista permitida del canal docker-local, igual que SQL.
        return (
            rdpanel.render(valores, fecha)
            .replace("homelab_rdpanel_", "rdpanel_")
            .replace("rdpanel_", "homelab_docker_rdpanel_")
        )
    raise ValueError()


def publicar(config, lote, ahora, base=BASE):
    extra = config.get("servicio")
    identidad = config.get("identidad") and config["motor"] == "authentik"
    campos = {"v", "t", "datos"} | ({"servicio"} if extra else set())
    seguridad = config.get("seguridad") and config["motor"] == "rustdesk"
    if seguridad and isinstance(lote, dict) and "seguridad" in lote:
        campos.add("seguridad")
        if "actividad" in lote:
            campos.add("actividad")
    if identidad and isinstance(lote, dict) and "identidad" in lote:
        campos.add("identidad")
    if (
        not isinstance(lote, dict)
        or set(lote) != campos
        or type(lote["v"]) is not int
        or lote["v"] != 1
    ):
        raise ValueError()
    fecha = lote["t"]
    if type(fecha) is not int or not 0 <= ahora - fecha <= 40:
        raise ValueError()
    motor = lector.alias(config["motor"])
    destino = base / "salida" / (motor + ".prom")
    if destino.exists():
        with destino.open() as f:
            anterior = int(f.readline().removeprefix("# ronda "))
        if fecha - anterior < 15:
            raise ValueError()
    if extra:
        if motor in ("pihole", extra):
            raise ValueError()
        adicional = servicio(extra, lote["servicio"], fecha)
    if motor in ("caddy", "vpn", "apps"):
        from aplicaciones import CONTRATO, render, eventos

        datos = lote["datos"]
        if datos is None:
            datos = dict.fromkeys(CONTRATO[motor])
        texto = render(motor, datos, fecha)
        if motor == "caddy":
            eventos(base, datos, fecha)
    elif motor == "pihole":
        texto = dns(lote["datos"], fecha)
    else:
        texto = docker(lote["datos"], fecha, config, base / "estado" / (motor + ".json"))
    if identidad:
        from aplicaciones import render

        try:
            texto += render(motor, lote.get("identidad"), fecha)
        except (ValueError, TypeError, OverflowError):
            texto += render(motor, {"identidad": None}, fecha)
    if seguridad:
        from aplicaciones import SEGURIDAD, render, eventos

        try:
            datos = lote.get("seguridad")
            texto += render(motor, datos, fecha)
        except (ValueError, TypeError, OverflowError):
            datos = dict.fromkeys(SEGURIDAD)
            texto += render(motor, datos, fecha)
        try:
            if "actividad" in lote:
                import actividad

                actividad.guardar(base, datos, fecha, lote["actividad"])
            else:
                eventos(base, datos, fecha, "rustdesk")
        except (OSError, ValueError):
            # La entrega de Docker y RD Panel es independiente del registro.
            print("Fallo al registrar eventos de RustDesk", file=sys.stderr)
    lector.guardar(destino, f"# ronda {fecha}\n" + texto, 0o640)
    if extra:
        lector.guardar(base / "salida" / (extra + ".prom"), adicional, 0o640)


class Receptor(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def do_POST(self):
        # Solo el proxy tiene acceso al socket y sustituye la cabecera recibida.
        origen = self.server.config.get(self.headers.get("X-Huella"))
        if origen is None:
            self.send_error(403)
            return
        try:
            if self.path != "/metricas" or self.headers.get("Transfer-Encoding"):
                raise ValueError()
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= LIMITE:
                raise ValueError()
            raw = self.rfile.read(n)
            if len(raw) != n:
                raise ValueError()
            publicar(origen, json.loads(raw), int(time.time()))
        except (ValueError, KeyError, TypeError, RecursionError, AttributeError, OverflowError):
            self.send_error(400)
            return
        except OSError:
            self.send_error(503)
            return
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    config = json.loads(Path("/etc/homelab-lotes/origenes.json").read_bytes())
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Receptor) as servidor:
        os.chmod(SOCKET, 0o660)
        servidor.config = config
        while True:
            servidor.handle_request()
