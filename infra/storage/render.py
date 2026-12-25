#!/usr/bin/env python3
"""Genera una unidad para un proyecto Compose con bibliotecas en ext4."""
import argparse
from pathlib import Path
import re
import subprocess
from uuid import UUID

SERVICES = {
    "music": "music navidrome",
    "media": "jellyfin radarr sonarr bazarr qbittorrent",
    "immich": "immich-server",
}


def path(value):
    p = Path(value)
    if not re.fullmatch(r"/[a-zA-Z0-9_./-]+", value) or ".." in p.parts or p.anchor != "/" or p == Path("/"):
        raise argparse.ArgumentTypeError("Usa una ruta absoluta simple fuera de la raíz.")
    return p


def render(project, stacks, mount, uuid, local=None):
    unit = subprocess.check_output(
        ["systemd-escape", "--path", "--suffix=mount", str(mount)], text=True
    ).strip()
    root = mount / project
    services = SERVICES[project]
    pre = [f"/usr/bin/findmnt -rn -M {mount} -S UUID={uuid} -t ext4 -O rw"]
    if project == "immich":
        for folder in ("upload", "library", "backups", "encoded-video"):
            pre.append(f"/usr/bin/test -f {root}/{folder}/.immich")
        for folder in ("thumbs", "profile"):
            pre.append(f"/usr/bin/test -f {local}/{folder}/.immich")
        pre.append("/usr/bin/docker compose up -d --no-recreate --pull never "
                   "--wait --wait-timeout 120 database redis")
    else:
        dirs = (".store", "shared") if project == "music" else (
            "library/movies", "library/tv", "torrents/movies", "torrents/tv"
        )
        pre += [f"/usr/bin/test -d {root}/{folder}" for folder in dirs]
    flags = "" if project == "music" else "--no-deps "
    lines = [
        "[Unit]", f"Description=Homelab - {project}", "Requires=docker.service",
        f"BindsTo={unit}", f"After=docker.service {unit}", "PartOf=docker.service",
        "", "[Service]", "Type=oneshot", "RemainAfterExit=yes",
        f"WorkingDirectory={stacks / project}",
        *(f"ExecStartPre={command}" for command in pre),
        f"ExecStart=/usr/bin/docker compose up -d {flags}--pull never --wait --wait-timeout 180 {services}",
        f"ExecStop=/usr/bin/docker compose stop -t 60 {services}",
        "TimeoutStartSec=360", "TimeoutStopSec=150",
        "", "[Install]", f"WantedBy={unit}", "",
    ]
    return "\n".join(lines)


def cleanup_guard(mount, uuid):
    """Condiciones para la instancia de limpieza del usuario de Media."""
    return (
        "[Service]\n"
        f"ExecCondition=/usr/bin/findmnt -rn -M {mount} -S UUID={uuid} -t ext4 -O rw\n"
        "ExecCondition=/usr/bin/systemctl --quiet is-active homelab-media.service\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=[*SERVICES, "cleanup"])
    parser.add_argument("--stacks", type=path)
    parser.add_argument("--mount", required=True, type=path)
    parser.add_argument("--uuid", required=True, type=UUID)
    parser.add_argument("--local", type=path, help="Directorio del SSD con thumbs y profile de Immich")
    args = parser.parse_args()
    if args.project == "cleanup":
        print(cleanup_guard(args.mount, args.uuid), end="")
        parser.exit()
    if not args.stacks:
        parser.error("Indica el directorio de los proyectos con --stacks")
    if args.project == "immich" and not args.local:
        parser.error("Immich necesita --local")
    print(render(**vars(args)), end="")
