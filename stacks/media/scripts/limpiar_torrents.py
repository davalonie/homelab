"""Retira de qBittorrent los torrents cuyo título ya no está en la biblioteca.

Radarr y Sonarr importan mediante enlaces duros, así que un torrent puede seguir
compartiendo sin ocupar disco adicional. Cuando se borra el título de la biblioteca,
sus archivos quedan con un único enlace y empiezan a ocupar espacio propio.
Sin --aplicar sólo muestra lo que haría.
"""

import argparse
import configparser
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


STACK = Path(__file__).resolve().parents[1]
QBITTORRENT = "http://127.0.0.1:8080/api/v2"
ARR = {"radarr": "http://127.0.0.1:7878/api/v3", "sonarr": "http://127.0.0.1:8989/api/v3"}
CATEGORIES = ("movies", "tv")
# Los trackers privados suelen exigir varios días compartiendo tras completar la descarga.
MINIMUM_HOURS = 96


def mounts(service):
    """Devuelve los montajes del contenedor del servicio en este proyecto, o None si no está en marcha."""
    ids = subprocess.run(
        ["docker", "ps", "-q",
         "--filter", f"label=com.docker.compose.project.working_dir={STACK}",
         "--filter", f"label=com.docker.compose.service={service}"],
        check=True, capture_output=True, text=True).stdout.split()
    if not ids:
        return None
    inspect = subprocess.run(["docker", "inspect", ids[0]], check=True, capture_output=True, text=True).stdout
    return {m["Destination"]: m["Source"] for m in json.loads(inspect)[0]["Mounts"]}


def call(url, headers, form=None):
    body = urlencode(form).encode() if form is not None else None
    with urlopen(Request(url, data=body, headers=headers), timeout=30) as response:
        text = response.read().decode()
    return json.loads(text) if text.lstrip().startswith(("[", "{")) else text


def qbittorrent_key(config_dir):
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    parser.read(Path(config_dir) / "qBittorrent/qBittorrent.conf")
    key = parser.get("WebUI", "APIKey", fallback="")
    if not key:
        raise ValueError("qBittorrent no tiene clave de API. Genera una en Opciones → WebUI.")
    return key


def arr_key(config_dir):
    text = (Path(config_dir) / "config.xml").read_text()
    start, end = text.find("<ApiKey>"), text.find("</ApiKey>")
    if start < 0 or end < 0:
        raise ValueError(f"No encuentro la clave de API en {config_dir}/config.xml.")
    return text[start + len("<ApiKey>"):end]


def queued_hashes():
    """Hashes que Radarr o Sonarr todavía tienen en cola, por ejemplo pendientes de importar."""
    hashes = set()
    for service, base in ARR.items():
        volumes = mounts(service)
        if volumes is None:
            continue
        headers = {"X-Api-Key": arr_key(volumes["/config"])}
        queue = call(f"{base}/queue?pageSize=1000", headers)
        hashes.update(r["downloadId"].lower() for r in queue["records"] if r.get("downloadId"))
    return hashes


def host_path(container_path, volumes):
    path = PurePosixPath(container_path)
    for target, source in sorted(volumes.items(), key=lambda item: -len(item[0])):
        if path == PurePosixPath(target) or PurePosixPath(target) in path.parents:
            return Path(source) / path.relative_to(target)
    return None


def link_counts(torrent, files, volumes):
    counts = {}
    for item in files:
        path = host_path(str(PurePosixPath(torrent["save_path"]) / item["name"]), volumes)
        try:
            counts[str(path)] = os.stat(path).st_nlink if path else None
        except FileNotFoundError:
            counts[str(path)] = None
    return counts


def verdict(torrent, counts, queued, now, hours=MINIMUM_HOURS):
    """Devuelve por qué se conserva el torrent, o None si se puede retirar."""
    if torrent["category"] not in CATEGORIES:
        return "categoría ajena a Radarr y Sonarr"
    if torrent["progress"] < 1 or torrent["completion_on"] <= 0:
        return "descarga incompleta"
    if torrent["hash"].lower() in queued:
        return "pendiente en Radarr o Sonarr"
    if now - torrent["completion_on"] < hours * 3600:
        return f"completado hace menos de {hours} h"
    if torrent.get("private") and torrent["seeding_time"] < hours * 3600:
        return f"tracker privado con menos de {hours} h compartiendo"
    if not counts or any(n is None for n in counts.values()):
        return "faltan archivos en disco"
    if any(n > 1 for n in counts.values()):
        return "sigue en la biblioteca"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aplicar", action="store_true", help="retira los torrents en lugar de sólo listarlos")
    args = parser.parse_args()

    volumes = mounts("qbittorrent")
    if volumes is None:
        raise ValueError("qBittorrent no está en marcha.")
    headers = {"Authorization": f"Bearer {qbittorrent_key(volumes['/config'])}"}
    queued = queued_hashes()
    now = time.time()
    removed = 0
    for torrent in call(f"{QBITTORRENT}/torrents/info", headers):
        files = call(f"{QBITTORRENT}/torrents/files?hash={torrent['hash']}", headers)
        reason = verdict(torrent, link_counts(torrent, files, volumes), queued, now)
        if reason:
            print(f"Se conserva: {torrent['name']} ({reason})")
            continue
        if args.aplicar:
            call(f"{QBITTORRENT}/torrents/delete", headers, {"hashes": torrent["hash"], "deleteFiles": "true"})
            removed += 1
        print(f"{'Retirado' if args.aplicar else 'Se retiraría'}: {torrent['name']}")
    if args.aplicar:
        print(f"Torrents retirados: {removed}.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"Limpieza de torrents: {error}")
