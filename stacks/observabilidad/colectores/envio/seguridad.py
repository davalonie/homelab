"""Observación de RustDesk. Métricas y actividad de un catálogo cerrado."""

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import tempfile
from contextlib import closing
from pathlib import Path

BASE = Path("/var/lib/homelab-seguridad")
NGINX = Path("/var/log/nginx/homelab.log")
BD = Path("/run/homelab-panel/panel.db")


def admin(cursores=None):
    # El subproceso aislado lee agregados y acciones nuevas. RD Panel guarda milisegundos UTC.
    from aplicaciones import SEGURIDAD

    ahora = time.time_ns() // 1_000_000
    datos = dict.fromkeys(SEGURIDAD["rd_admin"], 0)
    with closing(sqlite3.connect(BD.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as db:
        db.execute("PRAGMA query_only=ON")
        for categoria, total, recientes, ultima in db.execute(
            """
            SELECT CASE
                WHEN action = 'user.delete' THEN 'bajas'
                WHEN action IN ('user.password_reset', 'user.password_change') THEN 'claves'
                WHEN action GLOB 'settings.*' THEN 'ajustes'
                WHEN action GLOB 'user.*' OR action GLOB 'user_group.*' THEN 'usuarios'
                WHEN action GLOB 'device.*' OR action GLOB 'device_group.*' THEN 'dispositivos'
                WHEN action GLOB 'address_book.*' THEN 'agenda'
                WHEN action = 'server.command' THEN 'comandos'
                ELSE 'otros' END,
                count(*), count(*) FILTER (WHERE created_at > ?), max(created_at)
            FROM admin_audit WHERE created_at <= ? GROUP BY 1
            """,
            (ahora - 86_400_000, ahora),
        ):
            datos["acciones"] += total
            datos["ultima"] = max(datos["ultima"], ultima // 1000)
            datos[categoria] = total
            datos[categoria + "_24h"] = recientes
        if cursores is not None:
            from detalle import auditoria

            return datos, auditoria(db, cursores, ahora)
    return datos


def acciones(detalle=None):
    uid = BD.parent.stat().st_uid
    if not uid:
        raise ValueError()
    datos = json.loads(
        subprocess.check_output(
            [sys.executable, "-IB", __file__],
            input=json.dumps(detalle.estado.get("cursores", {}) if detalle else None).encode(),
            timeout=2,
            user=uid,
            group=BD.parent.stat().st_gid,
            extra_groups=[],
            stderr=subprocess.DEVNULL,
        )
    )

    if detalle is not None:
        datos, eventos = datos
        detalle.registros(eventos)
    return datos


def firewall():
    t, cifras = json.loads(Path("/run/homelab-contadores/cifras").read_bytes())
    if not 0 <= time.time() - t < 40:
        raise ValueError()
    return cifras


def actualizar(nombre, funcion):
    destino = BASE / (nombre + ".json")
    estado = json.loads(destino.read_bytes()) if destino.exists() else {}
    funcion(estado)
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado))
    os.replace(tmp, destino)
    return estado["total"]


def tipo_2xx(campos):
    from aplicaciones import TIPOS_2XX

    return campos[8] if len(campos) == 10 and campos[8] in TIPOS_2XX else "otros"


def acumular_nginx(total, linea):
    campos = linea.split()
    if len(campos) not in (7, 8, 10):
        raise ValueError()
    _, puerto, codigo, enviado, recibido, duracion, cabecera = campos[:7]
    if puerto not in ("80", "443") or not re.fullmatch(r"[1-5]\d\d", codigo):
        raise ValueError()
    total["http" if puerto == "80" else "https"] += 1
    if "c" + codigo[0] in total:
        total["c" + codigo[0]] += 1
    if codigo.startswith("2"):
        total["c2_" + tipo_2xx(campos)] += 1
    estado = {"401": "no_autorizado", "403": "prohibido", "404": "ausente", "429": "limitado"}.get(
        codigo
    )
    if estado:
        total[estado] += 1
    total["enviados"] += int(enviado)
    total["recibidos"] += int(recibido)
    total["duracion"] += float(duracion)
    if cabecera != "-":
        total["upstream"] += 1
        total["ttfb"] += float(cabecera)


def nginx(estado, detalle=None):
    from aplicaciones import CAMPOS_2XX, SEGURIDAD

    total = estado.setdefault("total", dict.fromkeys(SEGURIDAD["nginx"], 0))
    for k in CAMPOS_2XX:
        total.setdefault(k, 0)

    def procesar(path, offset):
        with path.open("rb") as f:
            stat = os.fstat(f.fileno())
            if stat.st_size < offset or stat.st_size - offset > 1048576:
                total["truncado"] += 1
                offset = max(0, stat.st_size - 1048576)
            f.seek(offset)
            for _ in range(25000):
                linea = f.readline(256)
                if not linea:
                    break
                if not linea.endswith(b"\n"):
                    if len(linea) == 256:
                        raise ValueError()
                    f.seek(-len(linea), 1)
                    break
                try:
                    texto = linea.decode("ascii")
                    acumular_nginx(total, texto)
                    if detalle is not None:
                        detalle.nginx(texto.split())
                except ValueError:
                    total["truncado"] += 1
            estado.update(inodo=stat.st_ino, offset=f.tell())

    if "inodo" in estado and estado["inodo"] != NGINX.stat().st_ino:
        anterior = NGINX.with_suffix(".log.1")
        if anterior.exists() and anterior.stat().st_ino == estado["inodo"]:
            procesar(anterior, estado["offset"])
        else:
            total["truncado"] += 1
        estado["offset"] = 0
    procesar(NGINX, estado.get("offset", 0))


def motor(estado, detalle=None):
    from aplicaciones import SEGURIDAD

    total = estado.setdefault("total", dict.fromkeys(SEGURIDAD["rd_motor"], 0))
    fin = int(time.time()) - 1
    inicio = estado.get("fin", fin - 60)
    if fin <= inicio:
        return
    if fin - inicio > 600:
        total["truncado"] += 1
        inicio = fin - 600
    # ProtectHome impide leer ~/.docker. Un directorio vacío evita el aviso
    # de la CLI y --timestamps distingue los dos flujos del contenedor de la CLI.
    with tempfile.TemporaryDirectory() as config:
        entorno = dict(os.environ, DOCKER_CONFIG=config)
        ids = subprocess.check_output(
            ["docker", "ps", "-q", "--filter", "label=com.docker.compose.service=panel"],
            timeout=3,
            env=entorno,
            stderr=subprocess.DEVNULL,
        ).split()
        if len(ids) != 1:
            raise ValueError()
        salida = subprocess.check_output(
            [
                "docker",
                "logs",
                "--timestamps",
                "--since",
                str(inicio),
                "--until",
                str(fin),
                "--tail",
                "1001",
                ids[0],
            ],
            timeout=4,
            env=entorno,
            stderr=subprocess.STDOUT,
        )
    lineas = [
        linea
        for linea in salida.splitlines()
        if re.match(rb"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ", linea)
    ]
    if len(lineas) > 1000:
        total["truncado"] += 1
    from detalle import clasificar

    for linea in lineas:
        clasificacion = clasificar(linea.partition(b" ")[2])
        if detalle is not None:
            detalle.motor(linea, clasificacion)
        linea = linea.lower()
        if b"probe" in linea and b"new relay request" in linea:
            total["sondas"] += 1
        comp, _, aviso = clasificacion
        if aviso:
            total[comp.lower() + "_avisos"] += 1
    estado["fin"] = fin


def panel(raw):
    from aplicaciones import SEGURIDAD
    from fuentes import muestras

    total = dict.fromkeys(SEGURIDAD["rd_panel"], 0)
    vistos = set()
    for nombre, etiquetas, n in muestras(raw):
        res = etiquetas.get("result")
        if nombre == "rdpanel_auth_login_attempts_total":
            vistos.add("login")
            total[
                {"success": "correctos", "failure": "fallos", "rate_limited": "limitados"}[res]
            ] += n
        elif nombre == "rdpanel_auth_api_token_requests_total":
            vistos.add("token")
            if res in ("failure", "rate_limited"):
                total["tokens_fallidos"] += n
        elif nombre == "rdpanel_audit_events_total":
            vistos.add("audit")
            total[{"stored": "auditorias", "rejected": "rechazadas", "error": "errores"}[res]] += n
            if res == "stored":
                total[
                    {"conn": "conexiones", "file": "transferencias", "alarm": "alarmas"}[
                        etiquetas["type"]
                    ]
                ] += n
    if vistos != {"login", "token", "audit"}:
        raise ValueError()
    return total


def recoger(raw, detalle=None):
    datos = {}
    for k, fn in [
        ("rd_panel", lambda: panel(raw)),
        ("rd_motor", lambda: actualizar("motor", lambda e: motor(e, detalle))),
        ("rd_admin", lambda: acciones(detalle)),
        ("nginx", lambda: actualizar("nginx", lambda e: nginx(e, detalle))),
        ("rd_firewall", firewall),
    ]:
        try:
            datos[k] = fn()
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            datos[k] = None
    return datos


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print(json.dumps(admin(json.loads(sys.stdin.read() or "null"))))
