"""Pruebas aisladas. El cliente Docker apunta solo a un socket simulado temporal."""
import http.server
import json
from pathlib import Path
import shutil
import socketserver
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import recolectar as mod

CONFIG = {"motor": "vm", "catalogo": {"privado/interno/1": ["multimedia", "video"]}}
NVME = {"disco": "principal", "dispositivo": "/dev/nvme0n1"}
IDENTIDAD = "a" * 64
FILA = [IDENTIDAD, "running", "inicio", 8, "healthy", 0, 50000, 100000,
        1073741824, "bridge", "espacio", "privado", "interno", "1", "False"]


def stats(n):
    return {"cpu_stats": {"cpu_usage": {"total_usage": n * 1000000000}},
            "memory_stats": {"usage": n * 1024},
            "networks": {"eth0": {"rx_bytes": n, "tx_bytes": 2*n}, "tun0": {"rx_bytes": 90*n}},
            "blkio_stats": {"io_service_bytes_recursive": [
                {"major": 8, "minor": 0, "op": "Read", "value": 20*n},
                {"major": 8, "minor": 0, "op": "Write", "value": 30*n}]}}


class DiscoLVM(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.raiz = base / "block"
        self.raiz.mkdir()
        self.disco = base / "disco"
        (self.disco / "device").mkdir(parents=True)
        (self.disco / "slaves").mkdir()
        (self.raiz / "8:0").symlink_to(self.disco)
        particion = self.disco / "particion"
        particion.mkdir()
        (particion / "partition").write_text("1")
        for minor, padre in enumerate((particion, base / "dm0", base / "dm1")):
            nodo = base / f"dm{minor}"
            (nodo / "slaves").mkdir(parents=True)
            (nodo / "slaves" / "origen").symlink_to(padre)
            (self.raiz / f"253:{minor}").symlink_to(nodo)
        self.devs = {(253, 0), (253, 1), (253, 2), (8, 0)}

    def test_una_capa_fisica_por_contenedor(self):
        bruto = stats(8)
        bruto["blkio_stats"]["io_service_bytes_recursive"] = [
            {"major": a, "minor": b, "op": op, "value": valor}
            for a, b in self.devs for op, valor in (("Read", 150), ("Write", 50 if a == 8 else 45))
        ]
        elegir = mod.dispositivo_io
        with patch.object(mod, "dispositivo_io", lambda devs: elegir(devs, self.raiz)):
            datos = mod.consumo(bruto, False)
            self.assertEqual(datos["read_bytes_total"], 150)
            self.assertEqual(datos["written_bytes_total"], 50)
            (self.raiz / "253:2").unlink()
            datos = mod.consumo(bruto, False)
            self.assertNotIn("read_bytes_total", datos)
            self.assertIn("cpu_seconds_total", datos)

    def test_dos_discos_o_sin_contador_fisico(self):
        self.assertIsNone(mod.dispositivo_io(self.devs - {(8, 0)}, self.raiz))
        otro = self.disco.parent / "otro"
        (otro / "device").mkdir(parents=True)
        (otro / "slaves").mkdir()
        (self.raiz / "8:16").symlink_to(otro)
        self.assertIsNone(mod.dispositivo_io(self.devs | {(8, 16)}, self.raiz))
        (self.disco.parent / "dm1" / "slaves" / "rama").symlink_to(otro)
        self.assertIsNone(mod.dispositivo_io(self.devs, self.raiz))

    def test_discos_por_montaje_y_cambios_de_letra(self):
        tabla = self.raiz.parent / "mountinfo"
        rutas = {"nvme": "/", "hdd": "/volumen"}
        (self.disco / "dev").write_text("8:0")
        (self.raiz / "8:2").symlink_to(self.disco / "particion")
        usb = self.raiz.parent / "usb"
        for sub in ("device", "slaves", "part"):
            (usb / sub).mkdir(parents=True)
        (usb / "part/partition").write_text("1")
        for minor in (16, 32):
            (usb / "dev").write_text(f"8:{minor}")
            (self.raiz / f"8:{minor+1}").symlink_to(usb / "part")
            tabla.write_text(f"1 0 8:2 / / rw - ext4 root rw\n2 1 8:{minor+1} / /volumen rw - ext4 usb rw\n")
            self.assertEqual(mod.discos_montados(rutas, self.raiz, tabla),
                             {(8, 0): "nvme", (8, minor): "hdd"})
        tabla.write_text("1 0 8:2 / / rw - ext4 root rw\n")
        self.assertEqual(mod.discos_montados(rutas, self.raiz, tabla), {(8, 0): "nvme"})
        tabla.write_text("1 0 8:2 / / rw - ext4 root rw\n2 1 8:2 / /volumen rw - ext4 root rw\n")
        self.assertEqual(mod.discos_montados(rutas, self.raiz, tabla), {})

    def test_desglose_solo_para_discos_conocidos(self):
        io = stats(1)
        filas = io["blkio_stats"]["io_service_bytes_recursive"]
        discos = {(8, 0): "nvme", (8, 16): "hdd"}
        self.assertNotIn("hdd_read_bytes_total", mod.consumo(io, True, discos))
        filas.extend([dict(f, minor=16, value=2*f["value"]) for f in filas])
        datos = mod.consumo(io, True, discos)
        self.assertEqual(datos["read_bytes_total"], 60)
        self.assertEqual(datos["written_bytes_total"], 90)
        self.assertEqual(datos["hdd_read_bytes_total"], 40)
        self.assertEqual(datos["nvme_written_bytes_total"], 30)
        filas.append(filas[-1])
        self.assertNotIn("written_bytes_total", mod.consumo(io, True, discos))
        with patch.object(mod, "dispositivo_io", return_value=None):
            self.assertNotIn("read_bytes_total", mod.consumo(io, True, {(8, 0): "nvme"}))


class MotorSimulado(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, datos):
        cuerpo = json.dumps(datos).encode()
        self.send_response(200)
        self.send_header("Api-Version", "1.51")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def do_HEAD(self):
        self.responder({})

    def do_GET(self):
        if self.path.startswith("/_ping"):
            self.responder({})
        elif "/containers/json?" in self.path:
            self.responder([{"Id": IDENTIDAD}])
        elif self.path.endswith("/json"):
            self.responder({
                "Id": IDENTIDAD, "RestartCount": 8,
                "State": {"Status": "running", "StartedAt": "inicio"},
                "HostConfig": {"NanoCpus": 0, "CpuQuota": 50000, "CpuPeriod": 100000,
                               "Memory": 1073741824, "NetworkMode": "bridge"},
                "NetworkSettings": {"SandboxID": "espacio"},
                "Config": {"Env": ["NO_PUBLICAR"], "Labels": {
                    "com.docker.compose.project": "privado",
                    "com.docker.compose.service": "interno",
                    "com.docker.compose.container-number": "1",
                    "com.docker.compose.oneoff": "False"}}})
        elif self.path == f"/v1.44/containers/{IDENTIDAD}/stats?stream=false&one-shot=true":
            self.responder(stats(6))
        else:
            self.send_error(404)


class Colectores(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.salida = self.base / "ejemplo.prom"
        self.estado = self.base / "estado.json"

    def obtener(self, tipo="docker", config=CONFIG, error=False):
        self.assertEqual(mod.ejecutar(tipo, config, self.estado, self.salida), int(error))
        texto = self.salida.read_text()
        self.assertNotRegex(texto, "NO_PUBLICAR|privado|interno|espacio|" + IDENTIDAD)
        self.assertEqual(self.salida.stat().st_mode & 0o777, 0o640)
        if shutil.which("promtool"):
            subprocess.run(["promtool", "check", "metrics"], input=texto, text=True, check=True)
        return {s.split("{")[0].removeprefix(f"homelab_{tipo}_"): float(s.split(" ")[1])
                for s in texto.splitlines() if not s.startswith("#")}

    @patch.object(mod, "discos_montados", return_value={(8, 0): "nvme", (8, 16): "hdd"})
    @patch.object(mod, "inventario", return_value=[FILA])
    @patch.object(mod, "estadisticas")
    def test_contadores_tras_alta_y_reinicio(self, estadisticas, inventario, discos):
        def carga(n):
            datos = stats(n)
            filas = datos["blkio_stats"]["io_service_bytes_recursive"]
            filas.extend([dict(f, minor=16, value=2*f["value"]) for f in filas])
            return datos
        inventario.return_value = [FILA.copy()]
        estadisticas.side_effect = [carga(n) for n in (20, 21, 100, 102)]
        for i, incremento in enumerate((0, 1, 1, 3)):
            if i == 2:
                inventario.return_value[0][2] = "nuevo"
            valores = self.obtener()
            for op, paso in (("read", 20), ("written", 30)):
                clave = op + "_bytes_total"
                self.assertEqual(valores[clave], incremento*3*paso)
                self.assertEqual(valores[clave], valores["nvme_"+clave]+valores["hdd_"+clave])

    @unittest.skipUnless(Path("/usr/bin/docker").exists(), "falta cliente Docker")
    def test_cliente_real_solo_socket_falso(self):
        ruta = str(self.base / "simulado.sock")
        with socketserver.ThreadingUnixStreamServer(ruta, MotorSimulado) as servidor:
            hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
            hilo.start()
            try:
                with patch.object(mod, "SOCKET", ruta):
                    self.assertEqual(mod.inventario(), [FILA[:4] + [None] + FILA[5:]])
                    datos = self.obtener()
                    self.assertEqual(datos["health"], 3)
                    self.assertEqual(datos["memory_bytes"], 6144)
            finally:
                servidor.shutdown()
                hilo.join()

    @patch.object(mod, "estadisticas")
    @patch.object(mod, "inventario")
    def test_ciclo(self, inventario, estadisticas):
        fila = FILA.copy()
        inventario.return_value = [fila]
        estadisticas.side_effect = [stats(n) for n in (10, 11, 1, 900, 920)]
        datos = self.obtener()
        self.assertEqual(datos["restarts_total"], 0)
        self.assertEqual(datos["cpu_limit_cores"], .5)
        self.assertEqual(datos["memory_limit_bytes"], 1073741824)
        self.assertEqual(datos["health"], 1)
        self.assertEqual(self.estado.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(IDENTIDAD, self.estado.read_text())
        datos = self.obtener()
        for clave, esperado in (("read_bytes_total", 20), ("written_bytes_total", 30),
                                ("receive_bytes_total", 1), ("transmit_bytes_total", 2),
                                ("cpu_seconds_total", 1)):
            self.assertEqual(datos[clave], esperado)
        fila[2:5] = ["segundo", 10, "starting"]
        datos = self.obtener()
        self.assertEqual((datos["restarts_total"], datos["recreations_total"]), (2, 0))
        self.assertEqual(datos["health"], 2)
        fila[0:5] = ["b"*64, "running", "tercero", 0, "unhealthy"]
        datos = self.obtener()
        self.assertEqual((datos["restarts_total"], datos["recreations_total"]), (2, 1))
        self.assertEqual(datos["receive_bytes_total"], 1)
        self.assertEqual(datos["health"], 0)
        fila[2] = "cuarto"
        self.assertEqual(self.obtener()["restarts_total"], 3)
        fila[1] = "exited"
        datos = self.obtener()
        self.assertEqual((datos["state"], datos["health"]), (0, 3))
        self.assertEqual((datos["running"], datos["exited"], datos["unchecked"]), (0, 1, 0))
        self.assertNotIn("memory_bytes", datos)

    def test_deduplicacion(self):
        bruto = stats(8)
        self.assertNotIn("receive_bytes_total", mod.consumo(bruto, False))
        bruto["networks"]["eth1"] = {"rx_bytes": 123}
        bruto["blkio_stats"]["io_service_bytes_recursive"].append(
            {"major": 250, "minor": 2, "op": "Read", "value": 100})
        elegir = mod.dispositivo_io
        with patch.object(mod, "dispositivo_io", lambda devs: elegir(devs, self.base)):
            self.assertEqual(mod.consumo(bruto, True), {"memory_bytes": 8192, "cpu_seconds_total": 8000000000})

    @patch.object(mod, "estadisticas", side_effect=OSError)
    @patch.object(mod, "inventario")
    def test_ausencia(self, inventario, _):
        inventario.return_value = [FILA, FILA[:-2] + ["2", "False"]]
        datos = self.obtener()
        self.assertEqual((datos["containers"], datos["unmapped"], datos["stats_success"]), (2, 1, 0))
        self.assertEqual((datos["running"], datos["healthy"]), (2, 2))
        self.assertNotIn("memory_bytes", datos)
        inventario.return_value = [FILA, FILA]
        self.assertEqual(self.obtener(error=True)["success"], 0)
        inventario.side_effect = OSError("NO_PUBLICAR")
        self.assertEqual(set(self.obtener(error=True)), {"success", "timestamp_seconds"})

    @patch.object(mod.subprocess, "run")
    def test_nvme(self, proceso):
        datos = {"serial_number": "NO_PUBLICAR", "smart_status": {"passed": False},
                 "user_capacity": {"bytes": 2000000000000},
                 "nvme_smart_health_information_log": {"percentage_used": 106, "available_spare": 5,
                    "critical_warning": 1, "media_errors": 4, "temperature": 44}}
        proceso.return_value = subprocess.CompletedProcess([], 8, json.dumps(datos))
        # La sustitución de subprocess.run impide invocar también promtool aquí.
        with patch.object(shutil, "which", return_value=None):
            informe = self.obtener("nvme", NVME)
            self.assertEqual((informe["healthy"], informe["percentage_used"], informe["media_errors_total"]), (0, 106, 4))
            proceso.return_value = subprocess.CompletedProcess([], 2, b"")
            self.assertEqual(set(self.obtener("nvme", NVME, True)), {"success", "timestamp_seconds"})
            del datos["nvme_smart_health_information_log"]["percentage_used"]
            datos["smart_status"]["passed"] = True
            proceso.return_value = subprocess.CompletedProcess([], 0, json.dumps(datos))
            informe = self.obtener("nvme", NVME)
            self.assertNotIn("percentage_used", informe)
            self.assertEqual(informe["healthy"], 1)


if __name__ == "__main__":
    unittest.main()
