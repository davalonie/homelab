"""Contrato de actividad de RustDesk con datos sintéticos."""

import gzip
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "colectores/envio"))
import actividad
import detalle
import paises
import aplicaciones

T = 1_767_225_600


class Actividad(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for sub in ("estado", "eventos"):
            (self.base / sub).mkdir()
        (self.base / "origen.key").write_bytes(b"x" * 32)

    def test_catalogo_aceptado_por_alloy(self):
        ruta = Path(__file__).resolve().parents[1] / "colectores/eventos/proxy.alloy"
        filtro = ruta.read_text().split('loki.process "actividad" {', 1)[1]
        selector = json.loads(filtro.split("selector = ", 1)[1].splitlines()[0])
        patron = re.compile(json.loads(selector.split(" !~ ", 1)[1]))
        extra = json.loads(filtro.split("selector = ", 2)[2].splitlines()[0])
        patron_extra = re.compile(json.loads(extra.split(" !~ ", 1)[1]))
        for i, codigo in enumerate(actividad.CATALOGO):
            linea = actividad.linea(T * 1000, codigo, "o-abcdef012345", i, 65)
            self.assertRegex(linea.rstrip(), patron)
            dato = actividad.ampliar(linea, codigo, "192.0.2.1", self.base / "paises.bin")
            self.assertRegex(dato.rstrip(), patron_extra)
            self.assertNotRegex(dato.rstrip() + " texto", patron_extra)
            self.assertNotRegex(dato.rstrip(), patron)
        login = actividad.linea(T * 1000, "login", "-", 0)
        self.assertNotRegex(login.replace("Acceso correcto", "texto sin validar"), patron)
        self.assertNotRegex(login.replace(" · - · ", " · 192.0.2.1 · "), patron)

    @patch("detalle.time.time", return_value=T)
    def test_investigacion_opcional(self, _):
        bandera = self.base / "investigar"
        bandera.touch()
        indice = self.base / "paises.bin"
        v4, v6 = self.base / "4.gz", self.base / "6.gz"
        ip6 = "2606:4700:4700::1111"
        with gzip.open(v4, "wt") as f:
            f.write("8.8.8.8\t8.8.8.8\tUS\n")
        with gzip.open(v6, "wt") as f:
            f.write(f"{ip6}\t{ip6}\tAU\n")
        paises.preparar([v4, v6], indice)
        self.assertEqual(paises.pais(indice, ip6), "AU")
        self.assertEqual(paises.pais(indice, "1.1.1.1"), "-")
        self.assertEqual(paises.pais(indice, "192.0.2.1"), "LOCAL")
        with self.assertRaises(ValueError):
            paises.preparar([v6, v4], indice)
        d = detalle.Detalle(self.base)
        d.agregar(T * 1000, "credenciales", "::ffff:8.8.8.8")
        d.nginx([str(T), "443", "401", "1", "1", "1", "1", ip6])
        d.nginx([str(T), "443", "200", "1", "1", "1", "1", "192.0.2.1"])
        d.nginx([str(T), "443", "403"])
        lotes = d.cerrar(T)
        actividad.guardar(self.base, {}, T, lotes)
        os.utime(self.base / "eventos/investigacion.log", (T, T))
        actividad.guardar(self.base, {}, T, lotes)
        ambito = self.base / "eventos"
        detalle_log = ambito / "investigacion.log"
        publico = (ambito / "actividad.log").read_text()
        privado = detalle_log.read_text()
        self.assertEqual(len(privado.splitlines()), 3)
        self.assertIn("ip=8.8.8.8 pais=US motivo=bad_credentials", privado)
        self.assertIn(f"ip={ip6} pais=AU motivo=401", privado)
        self.assertIn("ip=- pais=- motivo=403", privado)
        self.assertNotIn("192.0.2.1", privado)
        self.assertNotIn("8.8.8.8", publico)
        self.assertNotIn(ip6, publico)
        self.assertEqual(detalle_log.stat().st_mode & 0o007, 0)
        bandera.unlink()
        anterior = detalle.Detalle(self.base).cerrar(T + 60)[0][1]
        self.assertTrue(all(len(fila) == 3 for fila in anterior))
        for ip in ("-", "8.8.8.8 texto", "::ffff:8.8.8.8", "192.0.2.1:443", None):
            with self.assertRaises(ValueError):
                actividad.validar([[T * 1000, "login", "o-abcdef012345", ip]], T)
        with self.assertRaises(ValueError):
            actividad.validar([[T * 1000, "login", "-", "192.0.2.1"]], T)

    def test_descartes(self):
        estado = {}

        def ronda(n, segundos=60):
            return actividad.incidente(estado, 100, 100 + n, segundos)

        for _ in range(65):
            self.assertIsNone(ronda(6))
        self.assertEqual(len(estado["tasas"]), 60)
        for n in (18, 6, 18):
            self.assertIsNone(ronda(n))
        self.assertEqual(ronda(18), ("aviso", 18))
        self.assertIsNone(ronda(20))
        self.assertEqual(ronda(50), ("alto", 50))
        self.assertEqual(ronda(200), ("critico", 200))
        self.assertIsNone(ronda(300))
        self.assertEqual(ronda(75, 90), ("alto", 50))
        for _ in range(4):
            self.assertIsNone(ronda(0))
        self.assertIsNone(ronda(-1))
        for _ in range(4):
            self.assertIsNone(ronda(1))
        self.assertEqual(ronda(1), ("normal", 1))
        self.assertIsNone(ronda(2))
        self.assertEqual(max(estado["tasas"]), 6)
        self.assertIsNone(ronda(300, 180))

    def test_recogida_sin_latidos_y_404(self):
        estado = {}

        def ronda(n):
            return list(
                actividad.transiciones(estado, {"nginx": None if n is None else {"ausente": n}}, T)
            )

        self.assertEqual(ronda(0), [])
        self.assertEqual(ronda(9), [])
        self.assertEqual(ronda(19), [("ausentes", 10)])
        self.assertEqual(ronda(None), [("nginx_caida", 0)])
        self.assertEqual(ronda(None), [])
        self.assertEqual(ronda(19), [("nginx_vuelta", 0)])
        for t in (T, T + 900):
            aplicaciones.eventos(self.base, {"caddy": {}}, t)
        self.assertFalse((self.base / "eventos/proxy.log").exists())

    @patch("detalle.time.time", return_value=T)
    def test_rechazos_relay_y_origen(self, _):
        d = detalle.Detalle(self.base)
        for msg in (
            '[panel] {"level":"info","message":"[hbbs] WARN error"}',
            "[hbbs] WARN MUST_LOGIN rejected from 192.0.2.1:2345 no token",
            "[hbbr] INFO Relayrequest probe-test from 192.0.2.2:5678",
            "[hbbr] INFO Relay of 192.0.2.2:5678 closed",
            "[hbbr] INFO Relayrequest temporal from [::ffff:192.0.2.1]:5678",
            "[hbbr] INFO Relay of [::ffff:192.0.2.1]:5678 closed",
            '[panel] {"level":"error","message":"dato privado"}',
        ):
            d.motor(b"2026-01-01T00:00:00.000000001Z " + msg.encode())
        self.assertEqual([k for t, k, o in d.filas], ["sin_token", "inicio", "fin", "Panel_error"])
        self.assertEqual(len(set(o for t, k, o in d.filas[:3])), 1)
        self.assertNotEqual(d.filas[0][2], "-")
        self.assertNotEqual(d.filas[0][2], actividad.alias(b"y" * 32, "192.0.2.1"))
        d.nginx([str(T), "443", "401"])
        lotes = d.cerrar(T)
        actividad.guardar(self.base, {}, T, lotes)
        actividad.guardar(self.base, {}, T + 60, detalle.Detalle(self.base).cerrar(T + 60))
        log = (self.base / "eventos/actividad.log").read_text()
        self.assertEqual(len(log.splitlines()), 5)
        self.assertIn("sin token de acceso", log)
        self.assertIn("HTTP 401", log)
        self.assertNotRegex(log + d.path.read_text(), "192[.]0|privado|temporal|probe")

    @patch("detalle.time.time", return_value=T)
    def test_sql_cursores_y_privacidad(self, _):
        d = detalle.Detalle(self.base)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(
                "CREATE TABLE login_events(id INTEGER PRIMARY KEY, created_at, result, failure_reason, ip)"
            )
            db.execute(
                "CREATE TABLE admin_audit(id INTEGER PRIMARY KEY, created_at, action, actor_ip)"
            )
            db.execute("INSERT INTO admin_audit VALUES(1,?, 'user.delete', NULL)", (T * 1000,))
            d.registros(detalle.auditoria(db, {}, T * 1000))
            self.assertFalse(d.filas)
            db.execute(
                "INSERT INTO admin_audit VALUES(2,?, 'user.create','192.0.2.7')", (T * 1000,)
            )
            for motivo in ("unknown_user", "bad_credentials", "valor_privado"):
                db.execute(
                    "INSERT INTO login_events VALUES(NULL,?,'failure',?, '192.0.2.7')",
                    (T * 1000, motivo),
                )
            for _ in range(2):
                d.registros(detalle.auditoria(db, d.estado["cursores"], T * 1000))
        self.assertCountEqual(
            [k for t, k, o in d.filas], ["alta", "credenciales", "desconocido", "fallo"]
        )
        self.assertNotRegex(json.dumps(d.cerrar(T)) + d.path.read_text(), "privado|192[.]0")

    @patch("detalle.time.time", return_value=T)
    def test_limites_y_contrato(self, _):
        d = detalle.Detalle(self.base)
        for _ in range(97):
            d.agregar(T * 1000, "401")
        d.agregar(T * 1000, "login")
        filas = d.cerrar(T)[0][1]
        actividad.validar(filas, T)
        self.assertEqual(len(filas), 96)
        self.assertIn([T * 1000, "login", "-"], filas)
        self.assertIn([T * 1000, "rd_motor_recorte", "-"], filas)
        for malas in (
            filas + filas,
            [[T * 1000, "login", "192.0.2.1"]],
            [[T * 1000, "inventado", "-"]],
            [[(T - 541) * 1000, "login", "-"]],
        ):
            with self.assertRaises(ValueError):
                actividad.validar(malas, T)


if __name__ == "__main__":
    unittest.main()
