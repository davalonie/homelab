"""Contrato entre el lector del invitado y el publicador del canal privado."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import puente

FILA = [0, "running", "healthy", "a" * 64, "2026-01-01T10:00:00Z", 0, 0, -1, 0, 0,
        {"cpu_seconds_total": 10**9, "memory_bytes": 100}]
CONFIG = {"origen": 501, "destino": 502, "motor": "identidad",
          "catalogo": {"privado/detalle/1": ["acceso", "servidor"]}}


class PruebaPuente(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.estado = Path(tmp.name) / "estado"

    def recoger(self, filas, config=CONFIG):
        with patch.object(puente, "ejecutar_lxc", return_value=json.dumps(filas).encode()):
            return puente.recoger(config, self.estado)

    def test_inventario(self):
        texto, ok = self.recoger([FILA, [None, "exited", None]])
        self.assertEqual(ok, 1)
        self.assertIn('homelab_docker_unmapped{motor="identidad"} 1', texto)
        self.assertIn('homelab_docker_containers{motor="identidad"} 2', texto)
        self.assertIn('proyecto="acceso",servicio="servidor"', texto)
        for privado in ("privado", "detalle", "a"*64, "2026-01-01T"):
            self.assertNotIn(privado, texto)
        self.assertEqual(self.estado.stat().st_mode & 0o777, 0o600)

    def test_proyeccion_en_origen(self):
        fila = ["f"*64, "running", FILA[4], 0, "healthy", 0, 0, 0, 0,
                "bridge", "red-privada", "privado", "detalle", "1", "False"]
        temporal = [*fila[:-1], "True"]
        with patch.object(puente.lector, "inventario", return_value=[fila, temporal]), \
                patch.object(puente.lector, "estadisticas", return_value={}) as stats:
            filas = puente.lector.capturar(CONFIG["catalogo"], remoto=True)
        stats.assert_called_once_with(fila[0])
        datos = json.dumps(filas)
        for campo in (fila[0], "red-privada", "privado", "detalle"):
            self.assertNotIn(campo, datos)
        self.assertEqual(puente.validar(datos, CONFIG["catalogo"]), filas)
        self.assertEqual(filas[0][0], 0)
        self.assertEqual(filas[1], [None, "running", "healthy"])

    def test_datos_no_validos(self):
        for filas in ([FILA, FILA], [[True, *FILA[1:]]], [[-1, *FILA[1:]]],
                      [[1, *FILA[1:]]], [[0, "running", None]], [[None, "otro", None]],
                      [FILA[:-1]+[{"cpu_seconds_total": True}]],
                      [FILA[:-1]+[{"cpu_seconds_total": -1}]],
                      [FILA[:-1]+[{"memory_bytes": 2**64}]],
                      [FILA[:-1]+[{'serie_inyectada': 1}]], [[None, "running", None]] * 257):
            with self.subTest(filas=filas[:1]):
                texto, ok = self.recoger(filas)
                self.assertEqual(ok, 0)
                self.assertEqual(texto.count("\nhomelab_"), 2)
                self.assertFalse(self.estado.exists())

    def test_conservar_estado(self):
        self.recoger([FILA])
        antes = self.estado.read_bytes()
        with patch.object(puente, "ejecutar_lxc", side_effect=subprocess.TimeoutExpired("lector", 1)):
            texto, ok = puente.recoger(CONFIG, self.estado)
        self.assertEqual(ok, 0)
        self.assertIn('homelab_docker_success{motor="identidad"} 0', texto)
        self.assertEqual(self.estado.read_bytes(), antes)
        texto, ok = self.recoger([FILA[:-1]+[{"cpu_seconds_total": 3*10**9}]])
        self.assertEqual(ok, 1)
        self.assertRegex(texto, r'homelab_docker_cpu_seconds_total\{[^}]+\} 2\.0\n')

    def test_presupuesto(self):
        catalogo = {str(i): ["demo", f"servicio{i}"] for i in range(6)}
        _, ok = self.recoger([[i, *FILA[1:]] for i in range(6)], dict(CONFIG, catalogo=catalogo))
        self.assertEqual(ok, 0)
        self.assertFalse(self.estado.exists())

    def test_destino(self):
        base = self.estado.parent
        programa = puente.PUBLICAR.replace("/var/lib/homelab-docker-textfile", str(base))
        programa = programa.replace("grp.getgrnam('prometheus').gr_gid", "os.getgid()")
        programa = programa.replace("(0, gid, 0o40750)", "(os.getuid(), gid, 0o40750)")
        programa = programa.replace("fileno(), 0, gid", "fileno(), os.getuid(), gid")
        base.chmod(0o750)
        for nombre in ("identidad", "remoto"):
            subprocess.run(["python3", "-IB", "-c", programa, nombre], input=nombre.encode(), check=True)
        for nombre in ("identidad", "remoto"):
            destino = base / f"homelab_lxc_{nombre}.prom"
            self.assertEqual(destino.read_text(), nombre)
            self.assertEqual(destino.stat().st_mode & 0o777, 0o640)
