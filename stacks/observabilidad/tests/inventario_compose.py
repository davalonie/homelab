#!/usr/bin/env python3
"""Inventario de plantillas de Git. No evalúa .env ni consulta Docker."""

import csv
import re
import subprocess
import sys
from pathlib import Path

import yaml


def git(*args):
    return subprocess.check_output(["git", *args], cwd=Path(__file__).resolve().parents[3], text=True)


def filas(ruta, texto, leer):
    documento = yaml.safe_load(texto)
    for nombre, servicio in documento["services"].items():
        origen = "imagen"
        ref = servicio.get("image", "")
        if "build" in servicio:
            # La única construcción actual es de una etapa y usa Dockerfile.
            contexto = servicio["build"]
            if not isinstance(contexto, str):
                raise ValueError(f"Revisar build en {ruta}")
            dockerfile = leer(str(Path(ruta).parent / contexto / "Dockerfile"))
            (ref,) = re.findall(r"^FROM\s+([^\s]+)\s*$", dockerfile, re.MULTILINE | re.IGNORECASE)
            origen = "base de construcción local"
        valor = re.fullmatch(r"\$\{\w+:-(.+)\}", ref)
        if valor:
            ref = valor[1]
            origen = "imagen predeterminada"
        partes = re.fullmatch(r"([\w./-]+)(?::([\w.-]+))?(?:@(sha256:[a-f0-9]{64}))?", ref)
        if not partes:
            raise ValueError(f"Revisar imagen en {ruta}, servicio {nombre}")
        depende = ", ".join(sorted(servicio.get("depends_on", [])))
        yield (ruta, documento["name"], nombre, origen, *partes.groups(""), depende)


def main():
    revision = git("rev-parse", "HEAD").strip()

    def leer(ruta):
        return git("show", f"{revision}:{ruta}")

    registros = []
    for ruta in git("ls-tree", "-r", "--name-only", revision, "stacks").splitlines():
        # Los overlays modifican una plantilla y no son proyectos independientes.
        if Path(ruta).name in ("compose.yaml", "compose.cadvisor.yaml"):
            registros.extend(filas(ruta, leer(ruta), leer))
    salida = csv.writer(sys.stdout)
    salida.writerow(
        (
            "revisión",
            "plantilla",
            "proyecto",
            "servicio",
            "origen",
            "imagen",
            "etiqueta",
            "digest",
            "depends_on",
        )
    )
    salida.writerows((revision, *fila) for fila in registros)


if __name__ == "__main__":
    main()
