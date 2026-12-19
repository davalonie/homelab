"""Lectores locales. No se envían respuestas, excepciones ni etiquetas externas."""

import http.client
import json
import re
import socket
import sys
import sqlite3
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
import aplicaciones as a


def ejecutar(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=4)


def get(host, port, path, key=None):
    con = http.client.HTTPConnection(host, port, timeout=1.5)
    try:
        con.request("GET", path, headers={"X-Api-Key": key} if key else {})
        r = con.getresponse()
        if r.status != 200:
            raise ValueError()
        data = r.read(4194305)
        if len(data) > 4194304:
            raise ValueError()
        return data
    finally:
        con.close()


def muestras(txt):
    for line in txt.decode().splitlines():
        if line.startswith("#") or not line:
            continue
        metric, value = line.rsplit(" ", 1)
        yield metric.split("{", 1)[0], dict(re.findall(r'(\w+)="([^"]*)"', metric)), float(value)


def vpn():
    status = json.loads(ejecutar("tailscale", "status", "--json"))
    peers = (status.get("Peer") or {}).values()
    d = dict.fromkeys(a.VPN, 0)
    d.update(
        activo=int(status["BackendState"] == "Running"),
        conocidos=len(peers),
        online=sum(bool(p["Online"]) for p in peers),
    )
    campos = {
        "advertised_routes": "anunciadas",
        "approved_routes": "aprobadas",
        "health_messages": "avisos",
        "inbound_bytes_total": "entrada",
        "outbound_bytes_total": "salida",
    }
    for m, labels, n in muestras(ejecutar("tailscale", "metrics", "print")):
        nombre = m.removeprefix("tailscaled_")
        if nombre.endswith("_dropped_packets_total"):
            d["descartados"] += n
        k = campos.get(nombre)
        if k:
            d[k] += n
            if k in ("entrada", "salida"):
                via = labels.get("path", "")
                suf = "directa" if via.startswith("direct_") else "derp" if via == "derp" else "relay"
                d[k + "_" + suf] += n
    return {"tailscale": d}


def proxy(txt, hosts):
    if set(hosts.values()) != set(a.PROXY):
        raise ValueError()
    d = {k: dict.fromkeys(v, 0) for k, v in a.CONTRATO["caddy"].items()}
    for m, labels, n in muestras(txt):
        if labels.get("handler") != "subroute" or labels.get("host") not in hosts:
            continue
        row = d["http_" + hosts[labels["host"]]]
        nombre = m.removeprefix("caddy_http_")
        code = labels.get("code", "")
        tipo = {"101": "cambio", "206": "parcial"}.get(code, "normal")
        if nombre == "request_duration_seconds_count":
            clase = "c" + code[:1]
            if clase in row:
                row[clase] += n
            d["caddy"][tipo + "_n"] += n
        elif nombre == "response_duration_seconds_count":
            row["respuestas"] += n
        elif nombre == "response_duration_seconds_sum":
            row["primero"] += n
        elif nombre in ("request_duration_seconds_bucket", "response_duration_seconds_bucket"):
            prefix = "b" if nombre.startswith("request_") else "t"
            d["caddy"][prefix + str(a.CORTES.index(labels["le"]))] += n
        elif nombre == "request_duration_seconds_sum":
            d["caddy"][tipo + "_s"] += n
            row["segundos"] += n
        elif nombre in (
            "request_size_bytes_sum",
            "response_size_bytes_sum",
            "request_errors_total",
        ):
            k = {
                "request_size_bytes_sum": "entrada",
                "response_size_bytes_sum": "salida",
                "request_errors_total": "errores",
            }[nombre]
            row[k] += n
    return d


def pg(c, query):
    sql = query
    raw = ejecutar(
        "docker",
        "exec",
        c["Id"],
        "sh",
        "-ec",
        'PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=800" exec psql -qXAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"',
        "sh",
        sql,
    )
    return list(map(int, raw.strip().split(b"|")))


def addr(c):
    return next(v["IPAddress"] for v in c["NetworkSettings"]["Networks"].values() if v["IPAddress"])


def identidad(cs):
    d = dict.fromkeys(a.IDENTIDAD, 0)
    names = {
        "authentik_tasks_workers": "workers",
        "authentik_tasks_queued": "cola",
        "authentik_main_request_duration_seconds_sum": "segundos",
        "authentik_main_request_duration_seconds_count": "peticiones",
    }
    for m, labels, n in muestras(get(addr(cs["server"]), 9300, "/metrics")):
        if m in names:
            d[names[m]] += n
    d["logins"], d["fallos"], d["conexiones"], d["bytes"] = pg(
        cs["postgresql"],
        """SELECT count(*) FILTER (WHERE action='login'),count(*) FILTER (WHERE action='login_failed'),
    (SELECT numbackends FROM pg_stat_database WHERE datname=current_database()),pg_database_size(current_database())
    FROM authentik_events_event WHERE created >= now()-interval '24 hours'""",
    )
    return {"identidad": d}


def cache(c):
    with socket.create_connection((addr(c), 6379), timeout=1) as conn, conn.makefile("rb") as f:
        conn.sendall(b"INFO\r\n")
        cabecera = f.readline(64)
        if not cabecera.startswith(b"$") or not 0 < int(cabecera[1:]) <= 131072:
            raise ValueError()
        data = f.read(int(cabecera[1:]))
        values = dict(
            re.findall(rb"(?m)^(connected_clients|used_memory|total_commands_processed):(\d+)\r?$", data)
        )
        return dict(
            clientes=int(values[b"connected_clients"]),
            memoria=int(values[b"used_memory"]),
            comandos=int(values[b"total_commands_processed"]),
        )


def mongo(c):
    # El módulo opcional solo se carga en el lector de la VM.
    sys.path.append("/usr/local/lib/homelab-envio/deps")
    from pymongo import MongoClient, errors

    try:
        with MongoClient(
            addr(c),
            27017,
            directConnection=True,
            serverSelectionTimeoutMS=1200,
            socketTimeoutMS=1000,
            connectTimeoutMS=1000,
        ) as client:
            d = client.admin.command("serverStatus", maxTimeMS=800)
            return dict(
                clientes=int(d["connections"]["current"]),
                memoria=int(d["mem"]["resident"]) * 1048576,
                operaciones=sum(
                    int(d["opcounters"][k]) for k in ("insert", "query", "update", "delete")
                ),
            )
    except errors.PyMongoError as exc:
        raise ValueError() from exc


CACHE = Path("/var/lib/homelab-resumen")


def diferir(k, leer):
    # Guardar solo las cifras de la consulta cara, nunca rutas ni respuestas.
    if not CACHE.is_dir():
        return leer()
    f = CACHE / (k + ".json")
    ahora = int(time.time())
    if f.exists():
        try:
            t, r = json.loads(f.read_bytes())
            if 0 <= ahora - t < 285 and isinstance(r, dict) and set(r) == set(a.APPS[k].split()):
                return r
        except (ValueError, TypeError):
            pass
    r = leer()
    if any(type(n) not in (int, float) or not 0 <= n < 2**53 for n in r.values()):
        raise ValueError()
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps([ahora, r]))
    tmp.replace(f)
    return r


def app(k, cs):
    c = cs[{"requiem": "music", "immich": "immich-server", "overleaf": "sharelatex"}.get(k, k)]

    def path(d):
        return Path(next(m["Source"] for m in c["Mounts"] if m["Destination"] == d))

    def api(port, route, key):
        return json.loads(get(addr(c), port, route, key))

    def db(file, query):
        con = sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=0.3)
        try:
            con.execute("PRAGMA query_only=ON")
            deadline = time.monotonic() + 1
            con.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            return con.execute(query).fetchone()
        finally:
            con.close()

    if k == "mongo":
        return diferir(k, lambda: mongo(c))
    if k.startswith("redis_"):
        return cache(c)
    if k == "gluetun":
        mode = cs["qbittorrent"]["HostConfig"]["NetworkMode"]
        return dict(activo=int(c["State"]["Running"]), compartida=int(mode == "container:" + c["Id"]))
    if k == "qbittorrent":
        carpeta = path("/config") / "qBittorrent/BT_backup"
        guardados = sum(1 for p in carpeta.iterdir() if p.suffix == ".fastresume")
        try:
            data = json.loads(get(addr(c), 8080, "/api/v2/transfer/info"))
            return dict(guardados=guardados, api=int("dl_info_speed" in data))
        except ValueError:
            return dict(guardados=guardados, api=0)
    if k in ("radarr", "sonarr", "prowlarr"):
        key = ET.parse(path("/config") / "config.xml").findtext("ApiKey")

        def arr(route):
            return api(
                {"radarr": 7878, "sonarr": 8989, "prowlarr": 9696}[k],
                ("/api/v1/" if k == "prowlarr" else "/api/v3/") + route,
                key,
            )

        salud = len(arr("health"))
        if k == "prowlarr":
            return dict(salud=salud, indexadores=len(arr("indexerstatus")))
        q = arr("queue/status")
        return dict(
            cola=q["totalCount"],
            errores=int(q["errors"]),
            avisos=int(q["warnings"]),
            pendientes=arr("wanted/missing?pageSize=1")["totalRecords"],
            salud=salud,
        )
    if k == "bazarr":
        key = re.search(
            r"(?m)^  apikey: ([\w-]+)", (path("/config") / "config/config.yaml").read_text()
        )[1]
        return {
            campo: api(6767, "/api/" + ruta + "/wanted?length=1", key)["total"]
            for campo, ruta in [("series", "episodes"), ("peliculas", "movies")]
        }
    if k == "seerr":
        key = json.loads((path("/app/config") / "settings.json").read_bytes())["main"]["apiKey"]
        d = api(5055, "/api/v1/request/count", key)
        return {campo: d[campo] for campo in a.APPS[k].split()}
    port, route = {
        "jellyfin": (8096, "/health"),
        "navidrome": (4533, "/ping"),
        "immich": (2283, "/api/server/ping"),
        "overleaf": (80, "/status"),
        "requiem": (8000, "/health"),
        "aurral": (3001, "/"),
        "flaresolverr": (8191, "/"),
        "vaultwarden": (80, "/alive"),
    }[k]
    get(addr(c), port, route)

    def resumen():
        if k == "jellyfin":
            movies, episodes = db(
                path("/config") / "data/jellyfin.db",
                "SELECT count(*) FILTER(WHERE Type LIKE '%.Movie'), count(*) FILTER(WHERE Type LIKE '%.Episode') FROM BaseItems",
            )
            return dict(peliculas=movies, episodios=episodes)
        if k == "navidrome":
            return dict(
                zip(
                    ["pistas", "albumes", "artistas"],
                    db(
                        path("/data") / "navidrome.db",
                        "SELECT (SELECT count(*) FROM media_file),(SELECT count(*) FROM album),(SELECT count(*) FROM artist)",
                    ),
                )
            )
        if k == "vaultwarden":
            return dict(adjuntos=db(path("/data") / "db.sqlite3", "SELECT count(*) FROM attachments")[0])
        if k == "immich":
            elementos, conexiones, size = pg(
                cs["database"],
                "SELECT (SELECT count(*) FROM asset),numbackends,pg_database_size(current_database()) FROM pg_stat_database WHERE datname=current_database()",
            )
            return dict(elementos=elementos, conexiones=conexiones, bytes=size)

    if k in ("jellyfin", "navidrome", "immich", "vaultwarden"):
        return diferir(k, resumen)
    return {}


def recoger(config):
    motor = config["motor"]
    if motor == "vpn":
        return vpn()
    if motor == "caddy":
        return proxy(get("127.0.0.1", 2019, "/metrics"), config["hosts"])
    ids = ejecutar("docker", "ps", "-aq", "--filter", "label=com.docker.compose.service").split()
    cs = {}
    for c in json.loads(ejecutar("docker", "inspect", *ids)):
        l = c["Config"]["Labels"]
        key = l["com.docker.compose.service"]
        if l.get("com.docker.compose.project") not in config["proyectos"]:
            continue
        if c["State"]["Running"] or key == "gluetun":
            if key == "redis":
                key += "_" + l["com.docker.compose.project"]
            cs[key] = c
    if motor == "authentik":
        return identidad(cs)
    datos = {}
    for k in a.APPS:
        inicio = time.monotonic()
        try:
            datos[k] = dict(app(k, cs), segundos=time.monotonic() - inicio)
        except (
            ValueError,
            TypeError,
            ImportError,
            KeyError,
            IndexError,
            StopIteration,
            sqlite3.Error,
            ET.ParseError,
            subprocess.SubprocessError,
            OSError,
            http.client.HTTPException,
        ):
            datos[k] = None
    return datos
