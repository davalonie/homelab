"""Comprueba los archivos creados tras arrancar Alloy y el cambio de hora."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode

from retencion_loki import BASE, HTTP, iniciar, ports

sys.path.insert(0, str(BASE.parent / "colectores/envio"))
from actividad import ampliar, linea


def comprobar(carpeta):
    http, grpc, agent = ports()
    config = (
        (BASE / "loki.yaml").read_text().replace("/var/lib/loki-homelab", str(carpeta / "datos"))
    )
    (carpeta / "loki.yaml").write_text(
        config.replace(": 3100", f": {http}").replace(": 9096", f": {grpc}")
    )
    eventos = carpeta / "eventos"
    eventos.mkdir()
    config = (BASE.parent / "colectores/eventos/proxy.alloy").read_text()
    (carpeta / "lector.alloy").write_text(
        config.replace("/eventos/", f"{eventos}/").replace(":3100/", f":{http}/")
    )
    url = f"http://127.0.0.1:{http}"
    query = urlencode({"query": '{aplicacion=~"rustdesk|rd_actividad|caddy"}', "since": "5m"})

    def leer():
        with HTTP.open(url + "/loki/api/v1/query_range?" + query, timeout=5) as r:
            return sorted(
                (s["stream"]["aplicacion"], v)
                for s in json.load(r)["data"]["result"]
                for _, v in s["values"]
            )

    with iniciar(carpeta, url):
        args = [
            os.getenv("ALLOY", "alloy"),
            "run",
            "--disable-reporting",
            f"--server.http.listen-addr=127.0.0.1:{agent}",
            "lector.alloy",
        ]
        proc = subprocess.Popen(
            args, cwd=carpeta, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            for _ in range(40):
                if proc.poll() is not None:
                    raise RuntimeError("Falló Alloy")
                try:
                    with HTTP.open(f"http://127.0.0.1:{agent}/-/ready", timeout=1):
                        break
                except (URLError, TimeoutError):
                    time.sleep(0.25)
            else:
                raise TimeoutError("Alloy no arrancó")
            detalle = eventos / "investigacion.log"
            esperados = []
            for i, codigo in enumerate(("desconocido", "credenciales")):
                if i:
                    detalle.rename(eventos / "investigacion.anterior")
                    time.sleep(11)
                t = time.time_ns() // 1_000_000
                if not i:
                    (eventos / "proxy.log").write_text(f"{t // 1000} caddy info lectura_correcta\n")
                    (eventos / "rustdesk.log").write_text(
                        f"{t // 1000} rd_panel aviso incremento_fallos\n"
                    )
                    esperados.extend(
                        [("caddy", "lectura_correcta"), ("rustdesk", "incremento_fallos")]
                    )
                simple = linea(t, codigo, "o-abcdef012345", i)
                extra = ampliar(simple, codigo, "192.0.2.1", carpeta / "paises.bin")
                with (eventos / "actividad.log").open("a") as f:
                    f.write(simple)
                detalle.write_text(extra)
                for flujo, mensaje in (("rustdesk", simple), ("rd_actividad", extra)):
                    esperados.append((flujo, mensaje.rstrip().split(" ", 3)[3]))
                for _ in range(25):
                    time.sleep(1)
                    if leer() == sorted(esperados):
                        break
                else:
                    raise AssertionError(
                        f"Ronda {i + 1}, recibidos {len(leer())} de {len(esperados)}"
                    )
            print("Alloy recogió las cuatro fuentes tardías y el nuevo fichero tras la rotación.")
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as carpeta:
        comprobar(Path(carpeta))
