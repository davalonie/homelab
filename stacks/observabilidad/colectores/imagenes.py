#!/usr/bin/env python3
"""Lectura puntual para un informe privado. Solo Docker local, sin acceso al registro."""

import json
import re
import subprocess
import sys
from datetime import datetime, timezone

CONTENEDOR = """[
{{json .Id}},{{json .Image}},{{json .Config.Image}},{{json .Created}},
{{json .State.Status}},{{json .State.StartedAt}},{{json .RestartCount}},
{{with index .State "Health"}}{{json .Status}}{{else}}null{{end}},
{{json .HostConfig.Memory}},{{json .HostConfig.NanoCpus}},
{{json .HostConfig.CpuQuota}},{{json .HostConfig.CpuPeriod}},
{{with index .Config "Labels"}}
{{json (index . "com.docker.compose.project")}},
{{json (index . "com.docker.compose.service")}},
{{json (index . "com.docker.compose.container-number")}},
{{json (index . "com.docker.compose.oneoff")}}
{{else}}null,null,null,null{{end}}]""".replace("\n", "")
IMAGEN = """[{{json .Id}},{{json .Created}},{{json .RepoDigests}},
{{json .Os}},{{json .Architecture}},
{{with index .Config "Labels"}}{{json (index . "org.opencontainers.image.version")}}{{else}}null{{end}}]""".replace(
    "\n", ""
)


def cli(*args):
    return subprocess.run(
        ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args],
        env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"},
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=True,
        text=True,
    ).stdout.splitlines()


def leer():
    ids = cli("container", "ls", "--all", "--quiet", "--no-trunc")
    if len(ids) > 256 or any(not re.fullmatch("[a-f0-9]{64}", i) for i in ids):
        raise ValueError("inventario")
    filas = [json.loads(v) for v in cli("container", "inspect", "--format", CONTENEDOR, *ids)] if ids else []
    if sorted(r[0] for r in filas) != sorted(ids):
        raise ValueError("cambio de inventario")
    imagenes = {}
    resultado = []
    for (
        _,
        uid,
        ref,
        creada,
        estado,
        inicio,
        reinicios,
        salud,
        ram,
        nano,
        cuota,
        periodo,
        proyecto,
        servicio,
        replica,
        tarea,
    ) in filas:
        if not re.fullmatch("sha256:[a-f0-9]{64}", uid):
            raise ValueError("identidad")
        if uid not in imagenes:
            (linea,) = cli("image", "inspect", "--format", IMAGEN, uid)
            iid, fecha, digests, so, arq, version = json.loads(linea)
            if iid != uid:
                raise ValueError("imagen sustituida")
            imagenes[uid] = {
                "imagen_id": uid,
                "creada_imagen": fecha,
                "plataforma": f"{so}/{arq}",
                "referencias": digests or [],
                "version_oci": version or "",
            }
        resultado.append(
            dict(
                **imagenes[uid],
                proyecto=proyecto or "",
                servicio=servicio or "",
                replica=replica or "",
                puntual=str(tarea).lower() == "true",
                referencia=ref,
                creado_contenedor=creada,
                estado=estado,
                inicio=inicio,
                reinicios=reinicios,
                salud=salud or "",
                limite_ram=ram,
                limite_cpu=nano / 1e9 if nano else max(0, cuota) / (periodo or 100000),
            )
        )
    return {"fecha": datetime.now(timezone.utc).isoformat(), "contenedores": resultado}


if __name__ == "__main__":
    try:
        print(json.dumps(leer(), ensure_ascii=True, separators=(",", ":")))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        sys.exit("No se pudo verificar el inventario completo del motor")
