"""Prepara una copia de Compose para el lector Docker del LXC de observabilidad."""

import argparse
import json
import subprocess
import textwrap
from pathlib import Path

CARPETA = Path("/var/lib/homelab-docker-private/canal")
DESTINO = "/run/docker-metrics"
TRABAJO = Path(__file__).with_name("docker-local.yaml")


def preparar(texto):
    if any(v in texto for v in ("docker-local", DESTINO, str(CARPETA))):
        raise ValueError("Ya existe el trabajo o la carpeta de métricas")
    volumen = "        target: /etc/prometheus/prometheus.yml\n    volumes:\n"
    trabajos = "      scrape_configs:\n"
    if texto.count(volumen) != 1 or texto.count(trabajos) != 1:
        raise ValueError("Revisar el formato de la plantilla de Prometheus")
    montaje = textwrap.indent(
        f"""- type: bind
  source: {CARPETA}
  target: {DESTINO}
  read_only: true
  bind:
    create_host_path: false
""", "      ")
    trabajo = textwrap.indent(TRABAJO.read_text(), "        ")
    return texto.replace(volumen, volumen + montaje).replace(trabajos, trabajos + trabajo)


def validar(base, copia):
    def efectivo(ruta):
        cmd = ["docker", "compose", "--project-directory", str(base.parent.resolve()),
               "-f", str(ruta), "config", "--format", "json"]
        return json.loads(subprocess.check_output(cmd, timeout=30))

    original, nuevo = efectivo(base), efectivo(copia)
    montaje = nuevo["services"]["prometheus"]["volumes"].pop(0)
    if (montaje["type"] != "bind" or montaje["source"] != str(CARPETA)
            or montaje["target"] != DESTINO or not montaje["read_only"]
            or montaje.get("bind", {}).get("create_host_path", False)):
        raise ValueError("Montaje del canal inesperado")
    config = nuevo["configs"]["prometheus"]
    trabajo = textwrap.indent(TRABAJO.read_text(), "  ")
    if config["content"].count(trabajo) != 1:
        raise ValueError("Trabajo diferente al previsto")
    contenido = config["content"]
    config["content"] = contenido.replace(trabajo, "")
    if original != nuevo:
        raise ValueError("Se alteraría otra parte del stack")
    return contenido


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    if args.base.is_symlink() or not args.base.is_file():
        raise ValueError("Revisar Compose de origen")
    with args.salida.open("x") as f:
        f.write(preparar(args.base.read_text()))
    validar(args.base, args.salida)
    print("Configuración efectiva conservada salvo el montaje y el trabajo de Docker local")
