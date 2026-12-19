"""Lee un origen, abandona privilegios y entrega solo el lote local por TLS."""

import http.client
import json
import os
import pwd
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lotes

BASE = Path("/etc/homelab-envio")


def resumen(d):
    q = d["queries"]
    r = {
        k: q[k] for k in ("total", "blocked", "cached", "forwarded", "unique_domains", "frequency")
    }
    r.update({k: q["replies"][k.upper()] for k in ("nxdomain", "servfail", "refused")})
    lotes.dns(r, 0)
    return r


def recoger(config):
    if config["motor"] in ("caddy", "apps", "vpn"):
        import fuentes

        return fuentes.recoger(config)
    if config["motor"] == "pihole":
        p = pwd.getpwnam("pihole")
        raw = subprocess.check_output(
            ["/usr/local/bin/pihole", "api", "stats/summary"],
            timeout=8,
            user=p.pw_uid,
            group=p.pw_gid,
            extra_groups=[],
            stderr=subprocess.DEVNULL,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent"},
        )
        return resumen(json.loads(raw))
    claves = config["claves"]
    return {"filas": lotes.lector.capturar(claves, remoto=True), "version": lotes.version(claves)}


def enviar(host, datos, base=BASE):
    cuerpo = json.dumps(datos, allow_nan=False, separators=(",", ":")).encode()
    if len(cuerpo) > lotes.LIMITE:
        raise ValueError()
    ctx = ssl.create_default_context(cafile=str(base / "ca.crt"))
    ctx.load_cert_chain(base / "cliente.crt", base / "cliente.key")
    con = http.client.HTTPSConnection("receptor.invalid", 8443, context=ctx, timeout=5)
    # Conectar a la dirección privada configurada, conservando SNI y validación del nombre.
    con.sock = ctx.wrap_socket(socket.create_connection((host, 8443), 5), server_hostname=con.host)
    try:
        con.request("POST", "/metricas", cuerpo, {"Content-Type": "application/json"})
        if con.getresponse().status != 204:
            raise ValueError()
    finally:
        con.close()


def servicio(nombre):
    if nombre == "mssql":
        import sql_canal
        import sql_local

        raw = sql_local.read(sql_local.container(), *sql_local.credentials())
        sql_canal.parse(raw)
        return raw.decode("ascii")
    if nombre == "rdpanel":
        import rdpanel

        raw = subprocess.check_output(
            ["/bin/sh", "-ec", rdpanel.READ], timeout=12, stderr=subprocess.DEVNULL
        )
        return rdpanel.parse(raw.decode("ascii"))
    raise ValueError()


def lectura(funcion, argumento):
    try:
        return funcion(argumento)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
        http.client.HTTPException,
    ):
        return None


def preparar(config):
    lote = {"v": 1, "datos": lectura(recoger, config)}
    if config.get("seguridad") and config.get("servicio") == "rdpanel":
        import rdpanel
        import seguridad

        def capturar(_):
            ids = subprocess.check_output(
                ["docker", "ps", "-q", "--filter", "label=com.docker.compose.service=panel"],
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).split()
            if len(ids) != 1:
                raise ValueError()
            return subprocess.check_output(
                [
                    "docker",
                    "exec",
                    ids[0],
                    "wget",
                    "-T",
                    "5",
                    "-qO-",
                    "http://127.0.0.1:21114/metrics",
                ],
                timeout=9,
                stderr=subprocess.DEVNULL,
            )

        raw = lectura(capturar, None) or b""
        lote["servicio"] = lectura(lambda x: rdpanel.parse(x.decode("utf8")), raw)
        from detalle import Detalle

        detalle = lectura(Detalle, seguridad.BASE)
        lote["seguridad"] = lectura(lambda x: seguridad.recoger(x, detalle), raw)
        lotes_eventos = lectura(detalle.cerrar, int(time.time())) if detalle is not None else None
        if lotes_eventos is not None:
            lote["actividad"] = lotes_eventos
            if len(json.dumps(lote, separators=(",", ":")).encode()) > lotes.LIMITE:
                lote["actividad"] = lotes_eventos[-1:]
            # La auditoría y las IP tienen prioridad sobre los fragmentos de texto.
            if len(json.dumps(lote, separators=(",", ":")).encode()) > lotes.LIMITE:
                marca, filas = lote["actividad"][-1]
                lote["actividad"] = [
                    [marca, [f[:3] if len(f) == 5 and f[3] == "-" else f[:4] for f in filas]]
                ]
            if len(json.dumps(lote, separators=(",", ":")).encode()) > lotes.LIMITE:
                marca, filas = lote["actividad"][-1]
                lote["actividad"] = [[marca, [f[:3] for f in filas]]]
    elif "servicio" in config:
        lote["servicio"] = lectura(servicio, config["servicio"])
    if config.get("identidad"):
        import fuentes

        lote["identidad"] = lectura(fuentes.recoger, config)
    lote["t"] = int(time.time())
    return lote


def main():
    config = json.loads((BASE / "config.json").read_bytes())
    lote = preparar(config)
    if os.getuid() == 0:
        u = pwd.getpwnam("homelab-envio")
        os.setgroups([])
        os.setgid(u.pw_gid)
        os.setuid(u.pw_uid)
    enviar(config["host"], lote)
    return int(None in lote.values())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        sys.exit("Fallo de lectura o entrega del lote")
