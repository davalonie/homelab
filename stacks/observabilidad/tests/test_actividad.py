"""Contrato de actividad de RustDesk con datos sintéticos."""

import gzip
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "colectores/envio"))
import actividad
import detalle
import original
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
            dato = actividad.ampliar(
                linea, codigo, "192.0.2.1", self.base / "paises.bin"
            )
            self.assertRegex(dato.rstrip(), patron_extra)
            self.assertNotRegex(dato.rstrip() + " texto", patron_extra)
            self.assertNotRegex(dato.rstrip(), patron)
        self.assertIn(original.PATRON, patron_extra.pattern)
        login = actividad.linea(T * 1000, "login", "-", 0)
        self.assertNotRegex(
            login.replace("Acceso correcto", "texto sin validar"), patron
        )
        self.assertNotRegex(login.replace(" · - · ", " · 192.0.2.1 · "), patron)

    def test_fragmentos_permitidos(self):
        aviso = "Authentication failed from [::ffff:192.0.2.1]:123 for peer {} - invalid key"
        self.assertIn("for peer probe", original.motor(aviso.format("probe"), "hbbs"))
        self.assertEqual(
            original.motor(aviso.format("privado"), "hbbs"),
            "Authentication failed from [origen] for peer [oculto] - invalid key",
        )
        self.assertEqual(original.motor("ERROR valor privado", "hbbs"), original.OCULTO)
        panel = json.dumps(
            {
                "msg": "hbb admin command",
                "err": "control: hbbs: dial tcp 127.0.0.1:1234: connect: connection refused",
                "user": "privado",
            }
        )
        self.assertEqual(
            original.motor(panel, "Panel"),
            "hbb admin command · control: hbbs: dial tcp [destino]: connect: connection refused",
        )
        self.assertEqual(
            original.auditoria("login_events", "failure", "privado"),
            "login_events result=failure",
        )
        self.assertEqual(
            original.auditoria("admin_audit", "privado", None), original.OCULTO
        )
        for texto in (
            original.RECHAZO,
            original.motor(panel, "Panel"),
            original.SIN_TEXTO,
            original.motor(aviso.format("probe"), "hbbs"),
        ):
            actividad.validar([[T * 1000, "Panel_warn", "-", "-", texto]], T)
            with self.assertRaises(ValueError):
                actividad.validar(
                    [[T * 1000, "Panel_warn", "-", "-", texto + "\nprivado"]], T
                )

    @patch("detalle.time.time", return_value=T)
    def test_original_solo_en_detalle(self, _):
        ruta = self.base / "access.log"
        hora = time.strftime("%d/%b/%Y:%H:%M:%S %z", time.localtime(T))
        fila = f'192.0.2.1 - - [{hora}] "GET /api/v1/admin/auth/me?dato=privado HTTP/1.1" 401 70 "-" "privado"\n'
        ruta.write_text(fila + fila.replace("auth/me", "privado"))
        self.assertNotIn(
            "privado", str(original.acceso(fila.replace("auth/me", "privado")))
        )
        campos = [str(T), "443", "401", "1", "1", "1", "1", "192.0.2.1", "sesion", "1"]
        accesos = original.Accesos(ruta)
        self.assertEqual(accesos.buscar(campos, "401"), original.OCULTO)
        (self.base / "investigar").touch()
        d = detalle.Detalle(self.base)
        d.accesos = accesos
        d.nginx(campos)
        d.registros(
            (
                {},
                [
                    [
                        T * 1000,
                        "comando",
                        "",
                        original.auditoria("admin_audit", "server.command", None),
                    ]
                ],
            )
        )
        lotes = d.cerrar(T)
        actividad.validar(lotes[0][1], T)
        actividad.guardar(self.base, {}, T, lotes)
        privado = (self.base / "eventos/investigacion.log").read_text()
        self.assertIn(
            'mensaje_original="GET /api/v1/admin/auth/me HTTP/1.1" 401 70', privado
        )
        self.assertIn("nginx info", privado)
        self.assertIn("mensaje_original=admin_audit action=server.command", privado)
        self.assertNotIn("privado", privado)
        self.assertNotIn(
            "mensaje_original", (self.base / "eventos/actividad.log").read_text()
        )
        (self.base / "investigar").unlink()
        self.assertTrue(
            all(len(f) == 3 for f in detalle.Detalle(self.base).cerrar(T + 60)[0][1])
        )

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

    @patch("detalle.time.time", return_value=T)
    def test_una_denegacion_y_cuatro_respuestas(self, _):
        d = detalle.Detalle(self.base)
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE login_events(id, created_at, result, failure_reason, ip)")
            db.execute("CREATE TABLE admin_audit(id, created_at, action, actor_ip)")
            db.execute(
                "INSERT INTO login_events VALUES(1,?, 'failure','no_password','192.0.2.1')",
                (T * 1000,),
            )
            d.registros(detalle.auditoria(db, {"login_events": 0}, T * 1000))
        for op in ("sesion", "aprobaciones", "informacion", "login"):
            d.nginx([str(T), "443", "401", "1", "1", "1", "1", "192.0.2.1", op, "42"])
        self.assertEqual(
            [x[1] for x in d.filas],
            ["sin_clave", "401_sesion", "401_aprobaciones", "401_informacion", "401_login"],
        )
        self.assertEqual(sum(actividad.CATALOGO[x[1]][2] == "Acceso" for x in d.filas), 1)
        self.assertEqual(
            [actividad.CATALOGO[x[1]][4] for x in d.filas],
            ["aviso", "info", "info", "info", "aviso"],
        )
        d.nginx([str(T), "443", "401", "1", "1", "1", "1", "192.0.2.1", "contenido_libre", "42"])
        self.assertEqual(d.filas[-1][1], "401")
        d.motor(
            b"2026-01-01T00:00:00.000Z [hbbs] WARN Authentication failed from 192.0.2.1:2345 for peer privado - invalid key"
        )
        self.assertEqual(d.filas[-1][1], "clave_invalida")
        self.assertNotRegex(json.dumps(d.filas), "privado|contenido_libre|192[.]0")

    def test_causa_502_solo_con_evidencia(self):
        campos = [str(T), "443", "502", "1", "1", "0", "-", "192.0.2.1", "-", "42"]
        archivo = self.base / "error.log"
        self.assertEqual(detalle.codigo_http(campos, detalle.rechazos_upstream(archivo)), "502")
        fecha = time.strftime("%Y/%m/%d %H:%M:%S", time.localtime(T))
        archivo.write_text(
            fecha
            + ' [error] 1#1: *42 connect() failed (111: Connection refused) while connecting to upstream, client: 192.0.2.1, server: local, request: "GET /privado HTTP/1.1", upstream: "http://192.0.2.20:21114/privado"\n'
        )
        rechazos = detalle.rechazos_upstream(archivo)
        self.assertNotIn("privado", str(rechazos))
        self.assertEqual(detalle.codigo_http(campos, rechazos), "502_rechazo")
        for indice, valor in ((0, str(T + 60)), (7, "192.0.2.2"), (9, "43")):
            otros = campos.copy()
            otros[indice] = valor
            self.assertEqual(detalle.codigo_http(otros, rechazos), "502")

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

    @patch("detalle.time.time", return_value=T)
    def test_rafaga_privada(self, _):
        # Tres segundos de reloj, con una diferencia de dos entre extremos.
        ip = "192.0.2.18"
        (self.base / "investigar").touch()
        d = detalle.Detalle(self.base)
        registro = self.base / "access.log"
        codigos = ["200"] * 78 + ["401"] + ["404"] * 43
        with registro.open("w") as f:
            for i, codigo in enumerate(codigos):
                t = T - 17 + i // 60
                hora = time.strftime("%d/%b/%Y:%H:%M:%S %z", time.localtime(t))
                ruta = "/.env" if i == 119 else f"/privado/{i}"
                f.write(f'{ip} - - [{hora}] "GET {ruta}?x=secreto HTTP/1.1" {codigo} 51 "-" "-"\n')
                clase = "estaticos" if i < 62 else "html" if i < 78 else "-"
                d.nginx([str(t), "443", codigo, "1", "2", "0.1", "-", ip, clase, str(i)])
        grupos = original.rafagas(d.http, registro, tipos=d.tipos)
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0][0], ip)
        texto = grupos[0][1]
        self.assertEqual(
            texto,
            "Posible escaneo automatizado · 122 peticiones en 2 s · 122 rutas"
            " · 2xx 78 · 404 43 · 401 1 · rutas sensibles"
            " · 2xx por tipo · API 0 · HTML 16 · estáticos 62 · otros 0",
        )
        with patch("original.rafagas", return_value=grupos):
            lotes = d.cerrar(T)
        actividad.guardar(self.base, {"nginx": {"ausente": 10}}, T - 60, [])
        for _ in range(2):
            actividad.guardar(self.base, {"nginx": {"ausente": 53}}, T, lotes)
            os.utime(self.base / "eventos/investigacion.log", (T, T))
        privado = (self.base / "eventos/investigacion.log").read_text()
        publico = (self.base / "eventos/actividad.log").read_text()
        self.assertEqual(len(privado.splitlines()), 2)
        self.assertIn(texto, privado)
        self.assertIn("HTTP 401", privado)
        self.assertIn("ip=" + ip, privado)
        self.assertIn("43 en la ronda", publico)
        self.assertNotIn(ip, publico)
        self.assertNotIn("escaneo", publico)
        for dato in ("privado", ".env", "secreto"):
            self.assertNotIn(dato, privado + publico)
        ruta = Path(__file__).resolve().parents[1] / "colectores/eventos/proxy.alloy"
        selector = next(l for l in ruta.read_text().splitlines() if "selector =" in l and "rd_actividad" in l)
        patron = json.loads(json.loads(selector.split("selector = ")[1]).split(" !~ ")[1])
        for linea in privado.splitlines():
            self.assertRegex(linea, patron)
        self.assertNotRegex(privado.splitlines()[-1].replace("rutas sensibles", "secreto"), patron)
        with self.assertRaises(ValueError):
            actividad.validar([[T * 1000, "ausentes", "o-abcdef012345", ip, texto + " secreto"]], T)

    def test_desglose_sin_cruzar_origenes(self):
        from collections import Counter

        filas = [(T, "200", "/"), (T, "204", "/api"), (T, "401", "/otra")]
        tipos = {(T, "200"): Counter(html=2), (T, "204"): Counter(api=1)}
        self.assertEqual(
            original.desglose(filas, tipos),
            " · 2xx por tipo · API 1 · HTML 1 · estáticos 0 · otros 0",
        )
        tipos[T, "200"] = Counter(html=1, api=1)
        self.assertEqual(original.desglose(filas, tipos), "")
        self.assertEqual(original.desglose(filas, {}), "")

    def test_rafagas_por_origen(self):
        registro = self.base / "access.log"
        hora = time.strftime("%d/%b/%Y:%H:%M:%S %z", time.localtime(T))
        def escribir(n):
            return "".join(
                f'192.0.2.{i % 2 + 1} - - [{hora}] "GET /falta?v={i} HTTP/1.1" 404 5 "-" "-"\n'
                for i in range(n)
            )

        registro.write_text(escribir(18))
        self.assertEqual(original.rafagas({(T, "404"): 18}, registro), [])
        registro.write_text(escribir(20))
        self.assertEqual(original.rafagas({(T, "404"): 21}, registro), [])
        self.assertEqual(original.rafagas({(T, "404"): 19}, registro), [])
        grupos = original.rafagas({(T, "404"): 20}, registro)
        self.assertEqual(len(grupos), 2)
        for _, mensaje in grupos:
            self.assertIn("Ráfaga HTTP 404", mensaje)
            self.assertIn("10 peticiones", mensaje)
            self.assertNotIn("escaneo", mensaje)
            self.assertRegex(mensaje, original.RAFAGA)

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
