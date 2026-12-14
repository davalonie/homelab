"""Verifica borrado físico en Loki 3.7.11 con chunks sintéticos de 96 h y 1 h."""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "propuestas"))
from probar_logs import BASE, ports

HTTP = build_opener(ProxyHandler({}))


@contextmanager
def iniciar(carpeta, url, volcar="false"):
    args = [os.getenv("LOKI", "loki"), "-config.file=loki.yaml",
            f"-ingester.flush-on-shutdown={volcar}", "-ingester.min-ready-duration=0s",
            "-compactor.compaction-interval=3s", "-compactor.retention-delete-delay=1s"]
    with (carpeta / "piloto.log").open("a") as log:
        proc = subprocess.Popen(args, cwd=carpeta, stdout=log, stderr=log)
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError("Falló el proceso de Loki")
                time.sleep(.5)
                try:
                    with HTTP.open(url + "/ready", timeout=1) as respuesta:
                        if respuesta.status == 200:
                            break
                except (URLError, TimeoutError):
                    continue
            else:
                raise TimeoutError("Loki no respondió en el laboratorio")
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(25)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


def instantes(carpeta):
    # Identificador de chunk en el almacenamiento filesystem de Loki 3.7.11.
    ficheros = (carpeta / "datos/chunks/fake").glob("*/*")
    return {int(base64.b64decode(f.name).split(b":")[0], 16) for f in ficheros if f.is_file()}


def comprobar(carpeta):
    http, grpc, _ = ports()
    config = (BASE / "loki.yaml").read_text().replace("/var/lib/loki-homelab", str(carpeta / "datos"))
    (carpeta / "loki.yaml").write_text(config.replace(": 3100", f": {http}").replace(": 9096", f": {grpc}"))
    url = f"http://127.0.0.1:{http}"
    ahora = time.time_ns() // 1_000_000
    marcas = {h: ahora - h * 3600000 for h in (96, 1)}
    with iniciar(carpeta, url, volcar="true"):
        for h, ms in marcas.items():
            cuerpo = {"streams": [{"stream": {"aplicacion": "proxy", "grupo": f"h{h}"},
                                   "values": [[str(ms * 1_000_000), "http_4xx"]]}]}
            envio = Request(url + "/loki/api/v1/push", data=json.dumps(cuerpo).encode(),
                            headers={"Content-Type": "application/json"})
            with HTTP.open(envio, timeout=5) as respuesta:
                if respuesta.status != 204:
                    raise RuntimeError("Loki rechazó la muestra de prueba")
    if instantes(carpeta) != set(marcas.values()):
        raise RuntimeError("No se persistieron los dos bloques de prueba")
    with iniciar(carpeta, url):
        for _ in range(90):
            if instantes(carpeta) == {marcas[1]}:
                break
            time.sleep(2)
        else:
            raise TimeoutError("El compactor no eliminó el bloque caducado")
    if instantes(carpeta) != {marcas[1]}:
        raise RuntimeError("La eliminación no persistió tras detener Loki")
    print("Retención de 72 h comprobada. Eliminado el bloque de 96 h, conservado el de 1 h.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        comprobar(Path(tmp))
