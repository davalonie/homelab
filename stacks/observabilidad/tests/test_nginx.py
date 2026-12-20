"""Prueba las plantillas de Nginx en un socket Unix sin contactar con RD Panel."""

import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

NGINX = shutil.which(os.getenv("NGINX_BIN", "nginx"))
ENVIO = Path(__file__).resolve().parents[1] / "colectores/envio"
CASOS = [
    ("/api", "application/json", 204, "api"),
    ("/api/v1/demo", "text/html", 200, "api"),
    ("/aplicacion", "application/json", 200, "otros"),
    ("/assets/demo.js", "text/javascript; charset=utf-8", 200, "estaticos"),
    ("/assets/main.css", "text/css", 200, "estaticos"),
    ("/logo", "image/png", 200, "estaticos"),
    ("/login", "text/html; charset=utf-8", 200, "html"),
    ("/api/v1/admin/auth/me", "text/html", 401, "sesion"),
    ("/falta", "text/html", 404, "-"),
]


@unittest.skipUnless(NGINX, "Requiere nginx o NGINX_BIN")
class Plantillas(unittest.TestCase):
    def test_tipos(self):
        for modo in ("numerico", "investigacion"):
            with self.subTest(modo=modo), tempfile.TemporaryDirectory() as carpeta:
                self.verificar(modo, Path(carpeta))

    def verificar(self, modo, base):
        plantilla = (ENVIO / f"nginx-{modo}.conf").read_text()
        # El socket local no tiene puerto. Las rutas y respuestas son sintéticas.
        plantilla = plantilla.replace("$server_port", "443").replace(
            "/var/log/nginx/homelab.log", str(base / "registro")
        )
        rutas = "".join(
            f'location = {ruta} {{default_type "{mime}"; return {estado} "ok";}}\n'
            for ruta, mime, estado, _ in CASOS
        )
        (base / "nginx.conf").write_text(
            "daemon off; master_process off; error_log stderr; pid nginx.pid; events {}"
            "http {client_body_temp_path body; proxy_temp_path proxy; fastcgi_temp_path fast;"
            "uwsgi_temp_path uw; scgi_temp_path sc;\n"
            + plantilla
            + "server {listen unix:"
            + str(base / "web")
            + ";\n"
            + rutas
            + "}}"
        )
        with subprocess.Popen(
            [NGINX, "-e", "stderr", "-p", str(base), "-c", str(base / "nginx.conf")]
        ) as proc:
            try:
                for _ in range(100):
                    if (base / "web").exists() or proc.poll() is not None:
                        break
                    time.sleep(0.02)
                for ruta, *_ in CASOS:
                    with socket.socket(socket.AF_UNIX) as cliente:
                        cliente.settimeout(2)
                        cliente.connect(str(base / "web"))
                        cliente.sendall(
                            f"GET {ruta}?privado=1 HTTP/1.0\r\n\r\n".encode()
                        )
                        while cliente.recv(4096):
                            pass
            finally:
                proc.terminate()
        texto = (base / "registro").read_text()
        self.assertNotIn("privado", texto)
        lineas = texto.splitlines()
        self.assertEqual(len(lineas), len(CASOS))
        for linea, (ruta, _, estado, tipo) in zip(lineas, CASOS, strict=True):
            self.assertNotIn(ruta, linea)
            campos = linea.split()
            self.assertEqual(len(campos), 10)
            self.assertEqual(int(campos[2]), estado)
            if modo == "numerico" and estado == 401:
                tipo = "-"
            self.assertEqual(campos[8], tipo)
