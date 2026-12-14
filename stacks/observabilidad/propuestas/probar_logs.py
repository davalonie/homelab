"""Prueba efímera en loopback. Requiere binarios locales de Loki y Alloy."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler


BASE = Path(__file__).resolve().parent


def ports():
    with socket.socket() as a, socket.socket() as b, socket.socket() as c:
        for s in (a, b, c):
            s.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in (a, b, c)]


def probar_logs(work):
    http, grpc, agent = ports()
    config = (BASE / "loki.yaml").read_text()
    config = config.replace("/var/lib/loki-homelab", str(work / "data"))
    (work / "loki.yaml").write_text(config.replace(": 3100", f": {http}").replace(": 9096", f": {grpc}"))
    config = (BASE / "eventos.alloy").read_text()
    events = work / "eventos.log"
    config = config.replace("/var/log/observabilidad/eventos.log", str(events))
    (work / "eventos.alloy").write_text(config.replace(":3100/", f":{http}/"))
    # Solo dos líneas válidas, sin transportar el texto de las demás.
    events.write_text("error http_5xx\nwarn http_4xx extra\nextra info http_2xx\n"
                      "info desconocido\nerror tiempo_agotado\n")
    commands = [
        [os.getenv("LOKI", "loki"), "-config.file=loki.yaml"],
        [os.getenv("ALLOY", "alloy"), "run", "--disable-reporting",
         f"--server.http.listen-addr=127.0.0.1:{agent}", "eventos.alloy"],
    ]
    processes = []
    query = urlencode({"query": '{aplicacion="caddy"}', "since": "5m"})
    url = f"http://127.0.0.1:{http}/loki/api/v1/query_range?{query}"
    opener = build_opener(ProxyHandler({}))
    try:
        for command in commands:
            processes.append(subprocess.Popen(command, cwd=work))
        for _ in range(40):
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("Falló el arranque de Loki o Alloy")
            time.sleep(1)
            try:
                with opener.open(url, timeout=15) as res:
                    streams = json.load(res)["data"]["result"]
            except (URLError, TimeoutError):
                continue
            if streams:
                break
        else:
            raise TimeoutError("Loki no recibió los eventos de prueba")
        for stream in streams:
            labels = stream["stream"]
            if labels.get("nivel") != "error" or "filename" in labels:
                raise ValueError("Etiquetado incorrecto")
        lines = sorted(value[1] for s in streams for value in s["values"])
        if lines != ["http_5xx", "tiempo_agotado"]:
            raise ValueError("Filtrado incorrecto")
        for name, process in zip(("Loki", "Alloy"), processes):
            status = Path(f"/proc/{process.pid}/status")
            if status.exists():
                for line in status.read_text().splitlines():
                    if line.startswith("VmRSS:"):
                        print(f"{name} · RSS instantánea de prueba {int(line.split()[1]) / 1024:.1f} MiB")
        print("Correcto. Dos eventos válidos y tres descartados.")
    finally:
        for p in reversed(processes):
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as path:
        probar_logs(Path(path))
