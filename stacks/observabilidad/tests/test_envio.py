"""Contrato entre los emisores y el receptor de instantáneas."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

STACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STACK / "colectores/envio"))
import lotes
import origen
import rdpanel


class Lotes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for sub in ("salida", "estado"):
            (self.base / sub).mkdir()
        self.dns = {"motor": "pihole"}
        self.motor = {"motor": "demo", "catalogo": {"p/s/1": ["grupo", "web"]}}
        self.fila = [
            0,
            "running",
            "healthy",
            "a" * 64,
            "2026-01-01",
            0,
            0,
            -1,
            0,
            0,
            {"read_bytes_total": 100},
        ]
        self.datos = {
            "filas": [self.fila],
            "version": lotes.version(self.motor["catalogo"]),
        }
        self.cifras = dict.fromkeys(lotes.DNS, 0)
        self.cifras.update(total=12, frequency=0.1)

    def publicar(self, config, datos, t=100, edad=0):
        lotes.publicar(config, {"v": 1, "t": t, "datos": datos}, t + edad, self.base)
        return (self.base / "salida" / (config["motor"] + ".prom")).read_text()

    def test_solo_agregados(self):
        q = {
            "total": 12,
            "blocked": 0,
            "cached": 0,
            "forwarded": 0,
            "unique_domains": 0,
            "frequency": 0.1,
            "replies": {"NXDOMAIN": 0, "SERVFAIL": 0, "REFUSED": 0},
            "clients": ["privado"],
        }
        datos = origen.resumen({"queries": q, "domains": ["privado"]})
        self.assertEqual(datos, self.cifras)
        s = self.publicar(self.dns, datos)
        filtro = (
            (STACK / "colectores/docker-local.yaml")
            .read_text()
            .split('regex: "')[1]
            .split('"')[0]
        )
        nombres = [l.split("{")[0] for l in s.splitlines() if l.startswith("homelab_")]
        self.assertEqual(len(set(nombres)), 11)
        self.assertTrue(all(re.fullmatch(filtro, n) for n in nombres))
        self.assertFalse(re.fullmatch(filtro, "homelab_pihole_clients"))
        for extra in (
            {"dominio": "privado"},
            {"blocked": 13},
            {"cached": True},
            {"total": -1},
            {"frequency": float("nan")},
        ):
            with self.assertRaises(ValueError):
                self.publicar(self.dns, datos | extra, 160)
        self.assertEqual((self.base / "salida/pihole.prom").read_text(), s)

    def test_fechas_y_fallo(self):
        self.publicar(self.dns, self.cifras, edad=40)
        for t, edad in [(100, 0), (99, 0), (114, 0), (160, -1), (160, 41)]:
            with self.assertRaises(ValueError):
                self.publicar(self.dns, self.cifras, t, edad)
        s = self.publicar(self.dns, None, 160)
        self.assertIn('homelab_pihole_success{servicio="pihole"} 0', s)
        self.assertNotIn("queries", s)

    def test_continuidad_y_reinicio(self):
        self.publicar(self.motor, self.datos)
        self.fila[-1]["read_bytes_total"] += 10
        s = self.publicar(self.motor, self.datos, 160)
        self.assertRegex(s, r"read_bytes_total\{.*\} 10\n")
        self.fila[4] = "2026-01-02"
        self.fila[-1]["read_bytes_total"] = 1
        s = self.publicar(self.motor, self.datos, 220)
        self.assertRegex(s, r"read_bytes_total\{.*\} 10\n")
        self.assertRegex(s, r"restarts_total\{.*\} 1\n")
        self.assertNotIn(self.fila[3], s)
        previo = (self.base / "estado/demo.json").read_bytes()
        self.assertTrue(json.loads(previo))
        self.assertNotIn("read_bytes_total", self.publicar(self.motor, None, 280))
        self.assertEqual((self.base / "estado/demo.json").read_bytes(), previo)

    def test_fuentes_independientes(self):
        from unittest.mock import patch

        config = self.motor | {"servicio": "mssql"}
        lote = {"v": 1, "t": 100, "datos": self.datos, "servicio": None}
        with (
            patch.object(origen, "servicio", side_effect=OSError),
            patch.object(origen, "recoger", return_value=self.datos),
        ):
            self.assertEqual(origen.preparar(config) | {"t": 100}, lote)
        lotes.publicar(config, lote, 100, self.base)
        sql = self.base / "salida/mssql.prom"
        docker = self.base / "salida/demo.prom"
        self.assertIn("timestamp_seconds 0", sql.read_text())
        self.assertIn('success{motor="demo"} 1', docker.read_text())
        parcial = "X\n1|2|3|4|1|6|7|1.000|2.000\n"
        lote.update(t=160, servicio=parcial, datos=None)
        lotes.publicar(config, lote, 160, self.base)
        self.assertIn('success{motor="demo"} 0', docker.read_text())
        self.assertIn("homelab_docker_mssql_log_bytes 4", sql.read_text())
        self.assertNotIn("user_sessions", sql.read_text())
        previo = sql.read_text(), docker.read_text()
        with self.assertRaises(ValueError):
            lotes.publicar(
                config, lote | {"t": 220, "servicio": "datos privados"}, 220, self.base
            )
        self.assertEqual(previo, (sql.read_text(), docker.read_text()))

    def test_nginx_transicion_de_lotes(self):
        import aplicaciones

        config = self.motor | {"motor": "rustdesk", "servicio": "rdpanel", "seguridad": True}
        datos = {k: dict.fromkeys(v, 0) for k, v in aplicaciones.SEGURIDAD.items()}
        lote = {"v": 1, "datos": self.datos, "servicio": None, "seguridad": datos}
        destino = self.base / "salida/rustdesk.prom"
        lotes.publicar(config, lote | {"t": 100}, 100, self.base)
        self.assertIn('homelab_app_success{servicio="nginx"} 1', destino.read_text())
        self.assertNotIn('campo="c2_api"', destino.read_text())
        datos["nginx"].update(c2=4, c2_api=1, c2_html=1, c2_estaticos=2, c2_otros=0)
        lotes.publicar(config, lote | {"t": 160}, 160, self.base)
        for campo in aplicaciones.CAMPOS_2XX:
            self.assertIn(f'campo="{campo}"}} {datos["nginx"][campo]}\n', destino.read_text())
        datos["nginx"]["c2_desconocido"] = 1
        lotes.publicar(config, lote | {"t": 220}, 220, self.base)
        self.assertIn('homelab_app_success{servicio="nginx"} 0', destino.read_text())
        self.assertNotIn("c2_desconocido", destino.read_text())

    def test_restricciones_por_emisor(self):
        config = self.motor | {"servicio": "rdpanel"}
        datos = dict.fromkeys(rdpanel.NAMES, 1)
        lote = {"v": 1, "t": 100, "datos": self.datos, "servicio": datos}
        for otro in (self.motor, self.dns, self.motor | {"servicio": "mssql"}):
            with self.assertRaises(ValueError):
                lotes.publicar(otro, lote, 100, self.base)
        for extra in (
            {"usuario": 1},
            {"rdpanel_hbbs_up": 2},
            {"rdpanel_hbbs_up": True},
        ):
            with self.assertRaises(ValueError):
                lotes.publicar(
                    config, lote | {"servicio": datos | extra}, 100, self.base
                )
        lotes.publicar(config, lote, 100, self.base)
        rd = self.base / "salida/rdpanel.prom"
        self.assertEqual(
            sum(
                l.startswith("homelab_docker_rdpanel_")
                for l in rd.read_text().splitlines()
            ),
            11,
        )
        lotes.publicar(config, lote | {"servicio": None, "t": 160}, 160, self.base)
        self.assertIn("homelab_docker_rdpanel_success 0", rd.read_text())
        self.assertNotIn("hbbs_up", rd.read_text())

    def test_catalogo(self):
        for extra in (
            {"version": "otra"},
            {"filas": [self.fila, self.fila]},
            {"filas": [[1] + self.fila[1:]]},
            {"filas": [self.fila[:-1] + [{"ruta": 1}]]},
            {"nombres": []},
        ):
            with self.assertRaises(ValueError):
                self.publicar(self.motor, self.datos | extra)
        self.assertFalse((self.base / "estado/demo.json").exists())


if __name__ == "__main__":
    unittest.main()
