"""Simulación aislada y acelerada. Sin Docker real, SQL ni credenciales del homelab."""

import http.client
import json
import os
import resource
import ssl
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/lab/colectores")
import puente
import rdpanel
import sql_canal

# El receptor elige el catálogo por certificado. Los nombres nunca proceden del lote.
MOTORES = {"identidad": 3, "remoto": 1, "datos": 1}
CARPETA = Path("/salida")
MAXIMO = 16384


def catalogo(motor):
    return {f"privado/app{i}/1": ["grupo", f"servicio{i}"] for i in range(MOTORES[motor])}


def muestra(motor, paso):
    lector = puente.lector
    lector.inventario = lambda: [
        [f"{i:064x}", "running", "2026-01-01T00:00:00Z", 0, "healthy", 0, 0,
         0, 0, "bridge", f"red{i}", "privado", f"app{i}", "1", "False"]
        for i in range(MOTORES[motor])
    ]
    lector.estadisticas = lambda _: {
        "cpu_stats": {"cpu_usage": {"total_usage": paso * 1000000000}},
        "memory_stats": {"usage": 123456},
        "networks": {"eth0": {"rx_bytes": paso, "tx_bytes": 2 * paso}},
        "blkio_stats": {"io_service_bytes_recursive": [
            {"major": 8, "minor": 0, "op": "Read", "value": paso * 30},
            {"major": 8, "minor": 0, "op": "Write", "value": paso * 50}]}}
    lote = {"t": time.time_ns(), "docker": lector.capturar(catalogo(motor), remoto=True)}
    if motor == "datos":
        lote["sql"] = "3|2|1|0|123\n2|8192|4096|512|127|0|11|.001000|1.234567\n"
    if motor == "remoto":
        lote["rd"] = [1] * len(rdpanel.NAMES)
    return lote


def convertir(motor, lote):
    campos = {"datos": {"sql"}, "remoto": {"rd"}}.get(motor, set())
    if not isinstance(lote, dict) or set(lote) != {"t", "docker"} | campos:
        raise ValueError()
    t = lote["t"]
    if type(t) is not int or not 0 <= time.time_ns() - t < 30_000_000_000:
        raise ValueError()
    archivo = CARPETA / (motor + ".prom")
    if archivo.exists() and t <= int(archivo.read_text().splitlines()[0].split()[-1]):
        raise ValueError()
    sello = t // 1_000_000_000
    extra = ""
    if motor == "datos":
        extra = sql_canal.render(sql_canal.parse(lote["sql"].encode("ascii")), sello)
    if motor == "remoto":
        valores = dict(zip(sorted(rdpanel.NAMES), lote["rd"], strict=True))
        if any(type(n) is not int or not 0 <= n < 2**64 for n in valores.values()):
            raise ValueError()
        extra = rdpanel.render(rdpanel.parse("\n".join(f"{k} {v}" for k, v in valores.items())), sello)
    claves = catalogo(motor)
    filas = puente.validar(json.dumps(lote["docker"]).encode(), claves)
    if any(len(f) != (3 if f[0] is None else 11) for f in filas):
        raise ValueError()
    if 15 + sum(6 + (1 + len(f[10]) if f[1] == "running" else 0)
                for f in filas if f[0] is not None) > puente.MAX_SERIES:
        raise ValueError()
    lector = puente.lector
    salida = lector.Metricas("docker", f'motor="{motor}"')
    lector.docker({"catalogo": claves}, Path("/tmp") / motor, salida, filas)
    salida.agregar("timestamp_seconds", sello)
    salida.agregar("success", 1)
    lector.guardar(archivo, f"# ronda {t}\n" + salida.texto() + extra, 0o640)


def servidor():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    permitidos = json.loads(Path("/huellas.json").read_text())

    class Receptor(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            motor = permitidos.get(self.headers.get("X-Huella"))
            if not motor:
                self.send_error(403)
                return
            try:
                self.connection.settimeout(3)
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= MAXIMO or self.path != "/metricas":
                    raise ValueError()
                convertir(motor, json.loads(self.rfile.read(n)))
            except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
                self.send_error(400)
                return
            self.send_response(204)
            self.end_headers()

    with HTTPServer(("127.0.0.1", 8511), Receptor) as httpd:
        while True:
            httpd.handle_request()


def enviar(motor, lote, ruta="/metricas"):
    ctx = ssl.create_default_context(cafile="/tls/ca.crt")
    if motor:
        ctx.load_cert_chain(f"/tls/{motor}.crt", f"/tls/{motor}.key")
    conexion = http.client.HTTPSConnection("localhost", 8443, context=ctx, timeout=5)
    cuerpo = json.dumps(lote, separators=(",", ":")).encode()
    assert b"privado" not in cuerpo
    # Intenta sustituir la identidad del emisor con una huella válida.
    huella = ssl.PEM_cert_to_DER_cert(Path("/tls/datos.crt").read_text())
    import hashlib
    try:
        conexion.request("POST", ruta, cuerpo, {"Content-Type": "application/json",
                                               "X-Huella": hashlib.sha256(huella).hexdigest()})
        status = conexion.getresponse().status
        return status, len(cuerpo)
    finally:
        conexion.close()


def metricas():
    c = http.client.HTTPConnection("127.0.0.1", 9100, timeout=5)
    c.request("GET", "/metrics")
    respuesta = c.getresponse()
    assert respuesta.status == 200
    texto = respuesta.read().decode()
    c.close()
    assert "node_textfile_scrape_error 0" in texto
    return "\n".join(l for l in texto.splitlines() if l.startswith(("homelab_", "rdpanel_")))


def comprobar():
    lote = muestra("datos", 1)
    try:
        enviar(None, lote)
    except (OSError, http.client.HTTPException):
        pass
    else:
        raise AssertionError("Se esperaba rechazo TLS")
    assert enviar("ajeno", lote)[0] == 403
    assert enviar("datos", lote, "/otra")[0] == 403
    assert enviar("datos", {"x": "a" * 17000})[0] in (400, 413)
    assert enviar("identidad", lote)[0] == 400
    assert enviar("datos", dict(lote, t=1))[0] == 400
    assert enviar("datos", dict(lote, t=time.time_ns() + 60_000_000_000))[0] == 400
    assert enviar("datos", dict(lote, motor="otro"))[0] == 400
    assert enviar("datos", lote)[0] == 204
    assert enviar("datos", lote)[0] == 400
    antes = metricas()
    assert enviar("datos", dict(muestra("datos", 2), sql="dato invalido"))[0] == 400
    assert antes == metricas()
    print("mTLS, ruta, tamaño, origen, tiempo, repetición y rechazo sin sobrescritura correctos")


def corrida():
    tiempos = []
    flags = ["-IB"] if os.getenv("SIN_CACHE") == "1" else ["-I", "-X", "pycache_prefix=/tmp/cache"]
    for paso in range(2, 23):
        antes = resource.getrusage(resource.RUSAGE_CHILDREN)
        for motor in MOTORES:
            subprocess.run([sys.executable, *flags, __file__, motor, str(paso)], check=True)
        fin = resource.getrusage(resource.RUSAGE_CHILDREN)
        tiempos.append(1000 * (fin.ru_utime + fin.ru_stime - antes.ru_utime - antes.ru_stime))
    print("CPU ms por ronda de 3 procesos, mediana tras calentamiento", round(statistics.median(tiempos[1:]), 2))
    print("Pico RSS mayor hijo MiB", round(fin.ru_maxrss / 1024, 2))


def verificar():
    texto = metricas()
    assert "privado" not in texto and "homelab_docker_mssql_user_sessions 3" in texto
    assert "homelab_rdpanel_success 1" in texto
    lineas = texto.splitlines()
    for nombre in ("read", "written"):
        filas = [l for l in lineas if l.startswith(f"homelab_docker_{nombre}_bytes_total{{")]
        assert len(filas) == 5
        for fila in filas:
            pasos = 21 if 'motor="datos"' in fila else 20
            assert float(fila.split()[-1]) == pasos * (30 if nombre == "read" else 50)
    print("Node Exporter OK, cinco contenedores, contadores y agregados SQL y RD")


def consultas():
    from urllib.parse import urlencode
    from urllib.request import urlopen

    from vista_rdpanel import build

    def query(expr, t):
        url = "http://127.0.0.1:9090/api/v1/query?" + urlencode({"query": expr, "time": t})
        with urlopen(url, timeout=3) as r:
            return [float(v["value"][1]) for v in json.load(r)["data"]["result"]]

    for _ in range(30):
        t = time.time()
        try:
            if query('count_over_time(rdpanel_hbbs_poll_errors_total[10s]) >= 2', t):
                break
        except OSError:
            pass
        time.sleep(0.5)
    else:
        raise TimeoutError("Prometheus sin datos")
    assert query("node_textfile_scrape_error", t) == [0]
    assert query("sum(homelab_docker_success)", t) == [3]
    assert query("sum(homelab_docker_running)", t) == [5]
    assert query("homelab_docker_mssql_user_sessions", t) == [3]
    total = 0
    for panel in build()["panels"]:
        for target in panel.get("targets", []):
            expr = target["expr"]
            assert not query(expr, t)
            adaptada = expr.replace('{job="node",host="proxmox"}', '{job="docker-local"}')
            assert len(query(adaptada, t)) == 1, panel["id"]
            assert not query(adaptada, t + 151), panel["id"]
            total += 1
    print("Prometheus OK, consultas RD adaptadas y caducadas", total)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        {"servidor": servidor, "comprobar": comprobar, "corrida": corrida,
         "verificar": verificar, "consultas": consultas}[sys.argv[1]]()
    else:
        origen, paso = sys.argv[1:]
        estado, tam = enviar(origen, muestra(origen, int(paso)))
        assert estado == 204, estado
        if paso == "2":
            print(origen, tam, "bytes")
